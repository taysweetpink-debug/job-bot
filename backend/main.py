"""
FastAPI backend for Job Application Bot.
Replaces the Streamlit app — serves the React frontend via REST API.
"""
import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Optional

import yaml
from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, UploadFile, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
load_dotenv(Path(__file__).parent / ".env")

import backend.database as db
from core.ai_client import AIClient
from core.cover_letter_gen import generate_and_save_cover_letter
from core.job_qualifier import score_job_qualification
from core.resume_parser import process_resume
from database.models import ApplicationStatus, JobListing

CONFIG_PATH = ROOT / "config.yaml"

app = FastAPI(title="Job Bot API", version="1.0.0")

# ── CORS ───────────────────────────────────────────────────────────────────────

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        os.getenv("FRONTEND_URL", "http://localhost:5173"),
        "http://localhost:5173",
        "http://localhost:3000",
        "https://*.netlify.app",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Helpers ────────────────────────────────────────────────────────────────────

def load_config() -> dict:
    with open(CONFIG_PATH) as f:
        return yaml.safe_load(f)


def save_config(config: dict):
    with open(CONFIG_PATH, "w") as f:
        yaml.dump(config, f, default_flow_style=False)


def get_ai_client() -> AIClient:
    return AIClient(model=load_config()["ai"]["model"])


# ── Health ─────────────────────────────────────────────────────────────────────

@app.get("/api/health")
def health():
    """Used by frontend to check if Render has woken up."""
    return {"status": "ok"}


# ── Resume ─────────────────────────────────────────────────────────────────────

@app.get("/api/resume")
def get_resume():
    resume = db.get_latest_resume()
    if not resume:
        return {"resume": None}
    return {
        "resume": {
            "id": resume.id,
            "filename": resume.filename,
            "uploaded_at": resume.uploaded_at.isoformat(),
            "parsed": json.loads(resume.parsed_json),
        }
    }


@app.post("/api/resume/upload")
async def upload_resume(file: UploadFile = File(...)):
    """Accept PDF or DOCX, parse with AI, store in Supabase."""
    suffix = Path(file.filename).suffix.lower()
    if suffix not in (".pdf", ".docx", ".doc"):
        raise HTTPException(400, "Only PDF and DOCX files are supported.")

    # Write to a temp file so pdfplumber / python-docx can read it
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp.write(await file.read())
        tmp_path = tmp.name

    try:
        ai_client = get_ai_client()
        raw_text, parsed_json = process_resume(tmp_path, ai_client)
        resume = db.save_resume(
            filename=file.filename,
            file_path=tmp_path,
            raw_text=raw_text,
            parsed_json=parsed_json,
        )
        parsed = json.loads(parsed_json)
        return {
            "success": True,
            "resume": {
                "id": resume.id,
                "filename": resume.filename,
                "uploaded_at": resume.uploaded_at.isoformat(),
                "parsed": parsed,
            },
        }
    except Exception as e:
        raise HTTPException(500, str(e))
    finally:
        try:
            os.unlink(tmp_path)
        except Exception:
            pass


@app.put("/api/resume/skills")
def update_skills(body: dict):
    """Update the skills list on the latest resume."""
    resume = db.get_latest_resume()
    if not resume:
        raise HTTPException(404, "No resume found.")
    parsed = json.loads(resume.parsed_json)
    parsed["skills"] = body.get("skills", [])
    db.update_resume_parsed_json(resume.id, json.dumps(parsed))
    return {"success": True, "skills": parsed["skills"]}


# ── Config ─────────────────────────────────────────────────────────────────────

@app.get("/api/config")
def get_config():
    return load_config()


class ConfigBody(BaseModel):
    config: dict


@app.put("/api/config")
def put_config(body: ConfigBody):
    save_config(body.config)
    return {"success": True}


# ── Stats ──────────────────────────────────────────────────────────────────────

@app.get("/api/stats")
def get_stats():
    config = load_config()
    stats = db.get_stats()
    stats["daily_limit"] = config["rate_limiting"]["max_applications_per_day"]
    return stats


# ── Applications ───────────────────────────────────────────────────────────────

@app.get("/api/applications")
def get_applications(status: Optional[str] = None):
    try:
        st = ApplicationStatus(status) if status else None
    except ValueError:
        raise HTTPException(400, f"Invalid status: {status}")

    items = db.list_applications_with_jobs(st)
    result = []
    for app_obj, job in items:
        result.append({
            "application": {
                "id": app_obj.id,
                "job_id": app_obj.job_id,
                "resume_id": app_obj.resume_id,
                "qualification_score": app_obj.qualification_score,
                "qualification_notes": json.loads(app_obj.qualification_notes) if app_obj.qualification_notes else None,
                "cover_letter_text": app_obj.cover_letter_text,
                "status": app_obj.status.value,
                "error_message": app_obj.error_message,
                "applied_at": app_obj.applied_at.isoformat() if app_obj.applied_at else None,
                "created_at": app_obj.created_at.isoformat(),
            },
            "job": {
                "id": job.id,
                "source": job.source,
                "title": job.title,
                "company": job.company,
                "location": job.location,
                "salary_range": job.salary_range,
                "description": job.description,
                "quick_apply": job.quick_apply,
                "apply_url": job.apply_url,
            },
        })
    return {"applications": result}


class StatusBody(BaseModel):
    status: str


@app.put("/api/applications/{app_id}/status")
def update_application_status(app_id: int, body: StatusBody):
    try:
        st = ApplicationStatus(body.status)
    except ValueError:
        raise HTTPException(400, f"Invalid status: {body.status}")
    db.update_status(app_id, st)
    return {"success": True}


@app.put("/api/applications/{app_id}/cover_letter")
def update_cover_letter(app_id: int, body: dict):
    text = body.get("text", "")
    db.update_cover_letter(app_id, text, "")
    return {"success": True}


# ── Search (scrape jobs) ───────────────────────────────────────────────────────

# Track ongoing search so frontend can poll progress
_search_log: list[str] = []
_search_running: bool = False


@app.get("/api/search/status")
def search_status():
    return {"running": _search_running, "log": _search_log[-50:]}


@app.post("/api/search")
async def run_search(background_tasks: BackgroundTasks):
    global _search_running, _search_log
    if _search_running:
        raise HTTPException(409, "Search already running.")
    _search_log = []
    _search_running = True
    background_tasks.add_task(_do_search)
    return {"started": True}


async def _do_search():
    global _search_running, _search_log

    def log(msg: str):
        _search_log.append(msg)

    try:
        config = load_config()
        search_config = config["search"]
        from playwright.async_api import async_playwright
        from scrapers.base_scraper import create_browser_context
        from scrapers.indeed_scraper import IndeedScraper
        from scrapers.ziprecruiter_scraper import ZipRecruiterScraper

        async with async_playwright() as pw:
            context = await create_browser_context(pw, headless=True)
            page = await context.new_page()

            for source in search_config.get("sources", ["indeed"]):
                log(f"[{source.upper()}] Starting search...")
                try:
                    if source == "indeed":
                        scraper = IndeedScraper(page)
                    elif source == "ziprecruiter":
                        scraper = ZipRecruiterScraper(page)
                    else:
                        continue
                    jobs = await scraper.search_jobs(search_config)
                    inserted = db.bulk_insert_jobs(jobs)
                    log(f"[{source.upper()}] Found {len(jobs)}, inserted {inserted} new.")
                except Exception as e:
                    log(f"[{source.upper()}] Error: {e}")

            await context.close()
        log("Search complete.")
    except Exception as e:
        log(f"Fatal error: {e}")
    finally:
        _search_running = False


# ── Qualify ────────────────────────────────────────────────────────────────────

_qualify_log: list[str] = []
_qualify_running: bool = False


@app.get("/api/qualify/status")
def qualify_status():
    return {"running": _qualify_running, "log": _qualify_log[-50:]}


@app.post("/api/qualify")
async def run_qualify(background_tasks: BackgroundTasks):
    global _qualify_running, _qualify_log
    if _qualify_running:
        raise HTTPException(409, "Qualification already running.")
    _qualify_log = []
    _qualify_running = True
    background_tasks.add_task(_do_qualify)
    return {"started": True}


async def _do_qualify():
    global _qualify_running, _qualify_log

    def log(msg):
        _qualify_log.append(msg)

    try:
        config = load_config()
        threshold = config["ai"]["qualification_threshold"]
        tone = config["ai"]["cover_letter_tone"]

        resume = db.get_latest_resume()
        if not resume:
            log("No resume found.")
            return

        resume_parsed = json.loads(resume.parsed_json)
        ai_client = get_ai_client()
        jobs = db.list_jobs_without_application()
        log(f"{len(jobs)} jobs to qualify.")

        blacklist = [c.lower() for c in config.get("blacklist", {}).get("companies", [])]
        required_kw = [k.lower() for k in config.get("filters", {}).get("required_keywords", [])]

        qualified = 0
        skipped = 0

        for i, job in enumerate(jobs):
            log(f"[{i+1}/{len(jobs)}] {job.title} at {job.company}...")
            app_obj = db.create_application(job.id, resume.id)

            # Blacklist
            if any(b in job.company.lower() for b in blacklist):
                db.update_qualification(app_obj.id, 0.0, '{"reasoning":"Blacklisted company."}', ApplicationStatus.SKIPPED)
                skipped += 1
                continue

            # Required keywords
            if required_kw and not any(k in job.description.lower() for k in required_kw):
                db.update_qualification(app_obj.id, 0.0, '{"reasoning":"Missing required keywords."}', ApplicationStatus.SKIPPED)
                skipped += 1
                continue

            # AI scoring
            score, notes = score_job_qualification(resume_parsed, job, ai_client)
            if score >= threshold:
                try:
                    cl_text, cl_path = generate_and_save_cover_letter(resume_parsed, job, ai_client, tone)
                    db.update_cover_letter(app_obj.id, cl_text, cl_path)
                except Exception as e:
                    log(f"  Cover letter error: {e}")
                    cl_text = ""
                db.update_qualification(app_obj.id, score, notes, ApplicationStatus.QUALIFIED)
                qualified += 1
                log(f"  QUALIFIED ({score:.0%})")
            else:
                db.update_qualification(app_obj.id, score, notes, ApplicationStatus.SKIPPED)
                skipped += 1
                log(f"  Skipped ({score:.0%})")

            await asyncio.sleep(1.5)

        log(f"Done. {qualified} qualified, {skipped} skipped.")
    except Exception as e:
        log(f"Fatal error: {e}")
    finally:
        _qualify_running = False


# ── Apply ──────────────────────────────────────────────────────────────────────

_apply_log: list[str] = []
_apply_running: bool = False


@app.get("/api/apply/status")
def apply_status():
    return {"running": _apply_running, "log": _apply_log[-50:]}


@app.post("/api/apply/{app_id}")
async def apply_to_job(app_id: int, background_tasks: BackgroundTasks):
    app_obj = db.get_application(app_id)
    if not app_obj:
        raise HTTPException(404, "Application not found.")
    background_tasks.add_task(_do_apply, app_id)
    return {"started": True}


@app.post("/api/apply/bulk")
async def apply_bulk(background_tasks: BackgroundTasks):
    global _apply_running, _apply_log
    if _apply_running:
        raise HTTPException(409, "Apply already running.")
    _apply_log = []
    _apply_running = True
    background_tasks.add_task(_do_bulk_apply)
    return {"started": True}


async def _do_apply(app_id: int):
    from playwright.async_api import async_playwright
    from scrapers.base_scraper import create_browser_context
    from applicators.indeed_applicator import IndeedApplicator
    from applicators.ziprecruiter_applicator import ZipRecruiterApplicator

    app_obj = db.get_application(app_id)
    if not app_obj:
        return
    job = db.get_job(app_obj.job_id)
    resume = db.get_latest_resume()
    config = load_config()
    ai_client = get_ai_client()

    async with async_playwright() as pw:
        context = await create_browser_context(pw, headless=True)
        page = await context.new_page()
        if job.source == "indeed":
            applicator = IndeedApplicator(page, ai_client, None, config["application"])
        else:
            applicator = ZipRecruiterApplicator(page, ai_client, None, config["application"])

        # Monkey-patch db calls
        applicator.db = type("DB", (), {
            "update_status": lambda self, aid, st, e=None: db.update_status(aid, st, e)
        })()

        status = await applicator.apply(app_obj, job, resume)
        db.update_status(app_id, status)
        db.increment_daily_count()
        await context.close()


async def _do_bulk_apply():
    global _apply_running, _apply_log

    def log(msg):
        _apply_log.append(msg)

    try:
        config = load_config()
        daily_limit = config["rate_limiting"]["max_applications_per_day"]
        remaining = daily_limit - db.applications_today()
        approved = db.list_applications_with_jobs(ApplicationStatus.APPROVED)
        to_apply = approved[:remaining]
        log(f"{len(to_apply)} jobs to apply to ({remaining} slots left today).")

        for i, (app_obj, job) in enumerate(to_apply):
            log(f"[{i+1}/{len(to_apply)}] {job.title} at {job.company}...")
            await _do_apply(app_obj.id)
            log(f"  Done.")
            from utils.rate_limiter import human_delay
            await human_delay(config["rate_limiting"]["min_delay_s"], config["rate_limiting"]["max_delay_s"])

        log("Bulk apply complete.")
    except Exception as e:
        log(f"Error: {e}")
    finally:
        _apply_running = False
