"""
Supabase database client — replaces the local SQLite db_manager.py.
All operations return the same dataclass types defined in database/models.py.
"""
import json
import os
import sys
from datetime import datetime, date
from pathlib import Path
from typing import Optional

from supabase import create_client, Client
from dotenv import load_dotenv

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
load_dotenv(Path(__file__).parent / ".env")

from database.models import Resume, JobListing, Application, ApplicationStatus


def _get_client() -> Client:
    url = os.getenv("SUPABASE_URL")
    key = os.getenv("SUPABASE_KEY")
    if not url or not key:
        raise ValueError("SUPABASE_URL and SUPABASE_KEY must be set in environment.")
    return create_client(url, key)


def _parse_dt(val) -> Optional[datetime]:
    if not val:
        return None
    if isinstance(val, datetime):
        return val
    try:
        return datetime.fromisoformat(val.replace("Z", "+00:00"))
    except Exception:
        return None


def _row_to_resume(row: dict) -> Resume:
    return Resume(
        id=row["id"], filename=row["filename"], file_path=row.get("file_path", ""),
        raw_text=row.get("raw_text", ""), parsed_json=row.get("parsed_json", "{}"),
        uploaded_at=_parse_dt(row.get("uploaded_at")) or datetime.now(),
    )


def _row_to_job(row: dict) -> JobListing:
    return JobListing(
        id=row["id"], source=row["source"], external_id=row["external_id"],
        title=row["title"], company=row["company"], location=row.get("location", ""),
        salary_range=row.get("salary_range"), description=row.get("description", ""),
        quick_apply=bool(row.get("quick_apply", False)), apply_url=row.get("apply_url", ""),
        scraped_at=_parse_dt(row.get("scraped_at")) or datetime.now(),
    )


def _row_to_application(row: dict) -> Application:
    return Application(
        id=row["id"], job_id=row["job_id"], resume_id=row["resume_id"],
        qualification_score=row.get("qualification_score"),
        qualification_notes=row.get("qualification_notes"),
        cover_letter_text=row.get("cover_letter_text"),
        cover_letter_path=row.get("cover_letter_path"),
        status=ApplicationStatus(row.get("status", "pending")),
        error_message=row.get("error_message"),
        applied_at=_parse_dt(row.get("applied_at")),
        created_at=_parse_dt(row.get("created_at")) or datetime.now(),
    )


# ── Resumes ───────────────────────────────────────────────────────────────────

def save_resume(filename: str, file_path: str, raw_text: str, parsed_json: str) -> Resume:
    sb = _get_client()
    res = sb.table("resumes").insert({
        "filename": filename, "file_path": file_path,
        "raw_text": raw_text, "parsed_json": parsed_json,
    }).execute()
    return _row_to_resume(res.data[0])


def get_latest_resume() -> Optional[Resume]:
    sb = _get_client()
    res = sb.table("resumes").select("*").order("uploaded_at", desc=True).limit(1).execute()
    return _row_to_resume(res.data[0]) if res.data else None


def list_resumes() -> list[Resume]:
    sb = _get_client()
    res = sb.table("resumes").select("*").order("uploaded_at", desc=True).execute()
    return [_row_to_resume(r) for r in res.data]


def update_resume_parsed_json(resume_id: int, parsed_json: str):
    sb = _get_client()
    sb.table("resumes").update({"parsed_json": parsed_json}).eq("id", resume_id).execute()


# ── Job Listings ──────────────────────────────────────────────────────────────

def insert_job(job: JobListing) -> Optional[int]:
    """Insert job — returns new ID or None if duplicate."""
    sb = _get_client()
    try:
        res = sb.table("job_listings").insert({
            "source": job.source, "external_id": job.external_id,
            "title": job.title, "company": job.company, "location": job.location,
            "salary_range": job.salary_range, "description": job.description,
            "quick_apply": job.quick_apply, "apply_url": job.apply_url,
        }, returning="minimal").execute()
        # Fetch the new row to get its ID
        fetched = sb.table("job_listings").select("id").eq("source", job.source).eq("external_id", job.external_id).single().execute()
        return fetched.data["id"] if fetched.data else None
    except Exception:
        return None  # unique constraint violation = duplicate


def bulk_insert_jobs(jobs: list[JobListing]) -> int:
    inserted = 0
    for job in jobs:
        if insert_job(job) is not None:
            inserted += 1
    return inserted


def get_job(job_id: int) -> Optional[JobListing]:
    sb = _get_client()
    res = sb.table("job_listings").select("*").eq("id", job_id).single().execute()
    return _row_to_job(res.data) if res.data else None


def list_jobs_without_application() -> list[JobListing]:
    """Jobs that don't have an application record yet."""
    sb = _get_client()
    # Get all job IDs that have applications
    apps = sb.table("applications").select("job_id").execute()
    existing_ids = {a["job_id"] for a in apps.data}
    res = sb.table("job_listings").select("*").order("scraped_at", desc=True).execute()
    return [_row_to_job(r) for r in res.data if r["id"] not in existing_ids]


# ── Applications ──────────────────────────────────────────────────────────────

def create_application(job_id: int, resume_id: int) -> Application:
    sb = _get_client()
    res = sb.table("applications").insert({
        "job_id": job_id, "resume_id": resume_id, "status": "pending"
    }).execute()
    return _row_to_application(res.data[0])


def get_application(app_id: int) -> Optional[Application]:
    sb = _get_client()
    res = sb.table("applications").select("*").eq("id", app_id).single().execute()
    return _row_to_application(res.data) if res.data else None


def update_qualification(app_id: int, score: float, notes: str, status: ApplicationStatus):
    sb = _get_client()
    sb.table("applications").update({
        "qualification_score": score,
        "qualification_notes": notes,
        "status": status.value,
    }).eq("id", app_id).execute()


def update_cover_letter(app_id: int, text: str, path: str):
    sb = _get_client()
    sb.table("applications").update({
        "cover_letter_text": text, "cover_letter_path": path
    }).eq("id", app_id).execute()


def update_status(app_id: int, status: ApplicationStatus, error: str = None):
    sb = _get_client()
    data = {"status": status.value, "error_message": error}
    if status == ApplicationStatus.APPLIED:
        data["applied_at"] = datetime.utcnow().isoformat()
    sb.table("applications").update(data).eq("id", app_id).execute()


def list_applications(status: ApplicationStatus = None) -> list[Application]:
    sb = _get_client()
    q = sb.table("applications").select("*").order("created_at", desc=True)
    if status:
        q = q.eq("status", status.value)
    res = q.execute()
    return [_row_to_application(r) for r in res.data]


def list_applications_with_jobs(status: ApplicationStatus = None) -> list[tuple[Application, JobListing]]:
    sb = _get_client()
    q = sb.table("applications").select("*, job_listings(*)").order("created_at", desc=True)
    if status:
        q = q.eq("status", status.value)
    res = q.execute()
    result = []
    for r in res.data:
        app = _row_to_application(r)
        job_data = r.get("job_listings")
        if job_data:
            result.append((app, _row_to_job(job_data)))
    return result


# ── Daily Limits ──────────────────────────────────────────────────────────────

def applications_today() -> int:
    sb = _get_client()
    today = date.today().isoformat()
    res = sb.table("daily_limits").select("applications_sent").eq("date", today).execute()
    return res.data[0]["applications_sent"] if res.data else 0


def increment_daily_count():
    sb = _get_client()
    today = date.today().isoformat()
    existing = sb.table("daily_limits").select("id, applications_sent").eq("date", today).execute()
    if existing.data:
        new_count = existing.data[0]["applications_sent"] + 1
        sb.table("daily_limits").update({"applications_sent": new_count}).eq("date", today).execute()
    else:
        sb.table("daily_limits").insert({"date": today, "applications_sent": 1}).execute()


# ── Stats ─────────────────────────────────────────────────────────────────────

def get_stats() -> dict:
    sb = _get_client()
    apps = sb.table("applications").select("status").execute()
    counts = {}
    for a in apps.data:
        s = a["status"]
        counts[s] = counts.get(s, 0) + 1
    return {
        "total": len(apps.data),
        "qualified": counts.get("qualified", 0),
        "approved": counts.get("approved", 0),
        "applied": counts.get("applied", 0),
        "skipped": counts.get("skipped", 0),
        "failed": counts.get("failed", 0),
        "today": applications_today(),
    }
