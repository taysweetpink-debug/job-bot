import asyncio
import json
import sys
from pathlib import Path

import streamlit as st
import yaml

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from core.ai_client import AIClient
from core.cover_letter_gen import generate_and_save_cover_letter
from core.job_qualifier import score_job_qualification
from database.db_manager import DBManager
from database.models import ApplicationStatus
from scrapers.base_scraper import create_browser_context
from scrapers.indeed_scraper import IndeedScraper
from scrapers.ziprecruiter_scraper import ZipRecruiterScraper

st.set_page_config(page_title="Search — Job Bot", page_icon="🔍", layout="wide")
st.title("🔍 Job Search & Qualification")

db = DBManager()
config_path = Path(__file__).parent.parent.parent / "config.yaml"

with open(config_path) as f:
    config = yaml.safe_load(f)

search_config = config["search"]
ai_config = config["ai"]
app_config = config["application"]

# ── Status summary ─────────────────────────────────────────────────────────────

col1, col2, col3, col4 = st.columns(4)

all_apps = db.list_applications()
status_counts = {}
for a in all_apps:
    status_counts[a.status] = status_counts.get(a.status, 0) + 1

col1.metric("Qualified Jobs", status_counts.get(ApplicationStatus.QUALIFIED, 0))
col2.metric("Approved", status_counts.get(ApplicationStatus.APPROVED, 0))
col3.metric("Applied", status_counts.get(ApplicationStatus.APPLIED, 0))
col4.metric("Today's limit", f"{db.applications_today()} / {config['rate_limiting']['max_applications_per_day']}")

st.divider()

# ── Resume check ───────────────────────────────────────────────────────────────

resume = db.get_latest_resume()
if not resume:
    st.error("No resume found. Go to **Setup** and upload your resume first.")
    st.stop()

st.info(f"Using resume: **{resume.filename}**")
resume_parsed = json.loads(resume.parsed_json)


# ── Auto-apply toggle ──────────────────────────────────────────────────────────

auto_apply = st.sidebar.checkbox(
    "Auto-apply mode",
    value=app_config.get("auto_apply", False),
    help="When enabled, qualified jobs are applied to automatically without review.",
)
if auto_apply != app_config.get("auto_apply"):
    config["application"]["auto_apply"] = auto_apply
    with open(config_path, "w") as f:
        yaml.dump(config, f, default_flow_style=False)
    st.sidebar.success("Auto-apply setting saved.")

threshold = ai_config.get("qualification_threshold", 0.70)
tone = ai_config.get("cover_letter_tone", "professional")


# ── Scrape Jobs ────────────────────────────────────────────────────────────────

st.header("Step 1: Scrape Jobs")
st.write(f"Searching: **{', '.join(search_config['job_titles'])}** in **{search_config['location']}**")
st.write(f"Sources: **{', '.join(search_config['sources'])}**")

if st.button("🚀 Run Job Search", type="primary"):
    log_container = st.empty()
    progress_bar = st.progress(0)
    log_lines = []

    def log(msg):
        log_lines.append(msg)
        log_container.text("\n".join(log_lines[-20:]))

    async def run_scrape():
        from playwright.async_api import async_playwright
        async with async_playwright() as pw:
            context = await create_browser_context(pw, headless=False)
            page = await context.new_page()

            all_jobs = []
            sources = search_config.get("sources", ["indeed"])

            for i, source in enumerate(sources):
                log(f"[{source.upper()}] Starting search...")
                if source == "indeed":
                    scraper = IndeedScraper(page, db)
                elif source == "ziprecruiter":
                    scraper = ZipRecruiterScraper(page, db)
                else:
                    continue

                try:
                    jobs = await scraper.search_jobs(search_config)
                    inserted = db.bulk_insert_jobs(jobs)
                    all_jobs.extend(jobs)
                    log(f"[{source.upper()}] Found {len(jobs)} jobs, {inserted} new.")
                except Exception as e:
                    log(f"[{source.upper()}] Error: {e}")

                progress_bar.progress((i + 1) / len(sources) * 0.5)

            await context.close()
            return all_jobs

    with st.spinner("Opening browser and searching job boards..."):
        try:
            jobs = asyncio.run(run_scrape())
            st.success(f"Scraped {len(jobs)} jobs. Ready to qualify.")
        except Exception as e:
            st.error(f"Scraping failed: {e}")
            st.stop()


# ── Qualify Jobs ───────────────────────────────────────────────────────────────

st.divider()
st.header("Step 2: AI Qualification + Cover Letters")

unqualified = db.list_jobs_without_application()
st.write(f"**{len(unqualified)}** jobs awaiting qualification.")

if unqualified and st.button("🤖 Qualify Jobs & Generate Cover Letters", type="primary"):
    ai_client = AIClient()
    progress = st.progress(0)
    status_text = st.empty()
    results_placeholder = st.empty()

    qualified_count = 0
    skipped_count = 0

    blacklist = [c.lower() for c in config.get("blacklist", {}).get("companies", [])]
    required_kw = [k.lower() for k in config.get("filters", {}).get("required_keywords", [])]

    for i, job in enumerate(unqualified):
        status_text.text(f"Qualifying {i+1}/{len(unqualified)}: {job.title} at {job.company}...")

        # Blacklist check
        if any(b in job.company.lower() for b in blacklist):
            app = db.create_application(job.id, resume.id)
            db.update_qualification(app.id, 0.0, '{"reasoning": "Company is blacklisted."}', ApplicationStatus.SKIPPED)
            skipped_count += 1
            progress.progress((i + 1) / len(unqualified))
            continue

        # Required keyword check
        if required_kw:
            desc_lower = job.description.lower()
            if not any(kw in desc_lower for kw in required_kw):
                app = db.create_application(job.id, resume.id)
                db.update_qualification(app.id, 0.0, '{"reasoning": "Missing required keywords."}', ApplicationStatus.SKIPPED)
                skipped_count += 1
                progress.progress((i + 1) / len(unqualified))
                continue

        # Create application record
        app = db.create_application(job.id, resume.id)

        # Score the job
        score, notes = score_job_qualification(resume_parsed, job, ai_client)
        notes_data = json.loads(notes)

        if score >= threshold:
            # Generate cover letter
            try:
                cl_text, cl_path = generate_and_save_cover_letter(resume_parsed, job, ai_client, tone)
                db.update_cover_letter(app.id, cl_text, cl_path)
                new_status = ApplicationStatus.QUALIFIED
                qualified_count += 1
            except Exception as e:
                new_status = ApplicationStatus.QUALIFIED  # Still qualified, just no letter
                cl_text, cl_path = "", ""
        else:
            new_status = ApplicationStatus.SKIPPED
            skipped_count += 1

        db.update_qualification(app.id, score, notes, new_status)

        # Auto-apply if enabled
        if auto_apply and new_status == ApplicationStatus.QUALIFIED:
            db.update_status(app.id, ApplicationStatus.APPROVED)

        progress.progress((i + 1) / len(unqualified))

    status_text.text("")
    st.success(
        f"Done! **{qualified_count}** qualified, **{skipped_count}** skipped out of {len(unqualified)} jobs."
    )

    if auto_apply and qualified_count > 0:
        st.info("Auto-apply mode is ON. Approved jobs are ready to apply on the **Review** page.")
    elif qualified_count > 0:
        st.info(f"Go to the **Review** page to approve and apply to your {qualified_count} qualified jobs.")
