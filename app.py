"""
Job Application Bot — Main Entry Point
Run with: python -m streamlit run app.py
"""
import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")

st.set_page_config(
    page_title="Job Bot Dashboard",
    page_icon="🤖",
    layout="wide",
    initial_sidebar_state="expanded",
)

from database.db_manager import DBManager
from database.models import ApplicationStatus

db = DBManager()

# ── Header ─────────────────────────────────────────────────────────────────────

st.title("🤖 Job Application Bot")
st.caption("Your AI-powered job search assistant")

# ── Setup status ───────────────────────────────────────────────────────────────

api_ok = bool(os.getenv("ANTHROPIC_API_KEY", "").strip()) and not os.getenv("ANTHROPIC_API_KEY", "").startswith("your_")
resume = db.get_latest_resume()

if not api_ok or not resume:
    st.warning("**Setup required** — complete the checklist below before running a search.")
    c1, c2 = st.columns(2)
    with c1:
        if api_ok:
            st.success("✅ Anthropic API key configured")
        else:
            st.error("❌ API key missing → go to **Setup → API Key**")
    with c2:
        if resume:
            st.success(f"✅ Resume: {resume.filename}")
        else:
            st.error("❌ No resume → go to **Setup → Resume**")
    st.divider()


# ── Live Stats ──────────────────────────────────────────────────────────────────

all_apps_jobs = db.list_applications_with_jobs()

if all_apps_jobs:
    status_counts = {}
    for a, j in all_apps_jobs:
        status_counts[a.status] = status_counts.get(a.status, 0) + 1

    st.subheader("Dashboard")

    col1, col2, col3, col4, col5 = st.columns(5)
    col1.metric("Total Jobs Found", len(all_apps_jobs))
    col2.metric("Qualified", status_counts.get(ApplicationStatus.QUALIFIED, 0), help="AI score above threshold")
    col3.metric("Approved", status_counts.get(ApplicationStatus.APPROVED, 0))
    col4.metric("Applied", status_counts.get(ApplicationStatus.APPLIED, 0), delta=f"+{db.applications_today()} today")
    col5.metric("Failed / Manual", (
        status_counts.get(ApplicationStatus.FAILED, 0) +
        status_counts.get(ApplicationStatus.MANUAL, 0)
    ))

    st.divider()

    # ── Recent Activity ────────────────────────────────────────────────────────

    col_left, col_right = st.columns([2, 1])

    with col_left:
        st.subheader("Recent Applications")
        applied = [(a, j) for a, j in all_apps_jobs if a.status == ApplicationStatus.APPLIED]
        if applied:
            for app, job in applied[:8]:
                with st.container(border=True):
                    c1, c2, c3 = st.columns([3, 1, 1])
                    c1.markdown(f"**{job.title}** at {job.company}")
                    c1.caption(f"{job.location} · {job.source}")
                    score = app.qualification_score or 0
                    color = "🟢" if score >= 0.85 else "🟡" if score >= 0.70 else "🔴"
                    c2.markdown(f"{color} {score:.0%}")
                    if app.applied_at:
                        c3.caption(app.applied_at.strftime("%b %d"))
        else:
            st.info("No applications submitted yet. Head to **Search** to find jobs.")

    with col_right:
        st.subheader("Status Breakdown")
        status_labels = {
            ApplicationStatus.APPLIED: "✅ Applied",
            ApplicationStatus.QUALIFIED: "🟡 Qualified",
            ApplicationStatus.APPROVED: "👍 Approved",
            ApplicationStatus.SKIPPED: "⏭️ Skipped",
            ApplicationStatus.FAILED: "❌ Failed",
            ApplicationStatus.MANUAL: "🖐️ Manual",
        }
        for status, label in status_labels.items():
            count = status_counts.get(status, 0)
            if count > 0:
                st.markdown(f"{label}: **{count}**")

        st.divider()
        today_count = db.applications_today()
        import yaml
        with open(ROOT / "config.yaml") as f:
            cfg = yaml.safe_load(f)
        daily_limit = cfg["rate_limiting"]["max_applications_per_day"]
        pct = min(today_count / daily_limit, 1.0)
        st.markdown(f"**Today's applications:** {today_count} / {daily_limit}")
        st.progress(pct)

else:
    # First-time user
    st.subheader("Welcome! Here's how to get started:")
    steps = [
        ("1", "📄", "Upload Resume", "Go to **Setup → Resume** and upload your PDF or DOCX resume. AI will parse it automatically."),
        ("2", "🔍", "Configure Search", "Go to **Setup → Search Settings** and enter your target job titles, location, and salary."),
        ("3", "🚀", "Run a Search", "Go to **Search** and click **Run Job Search**. The bot opens a browser — log in to Indeed/ZipRecruiter once."),
        ("4", "✅", "Review & Apply", "Go to **Review** to see qualified jobs with AI-generated cover letters. Approve and apply with one click."),
    ]
    for num, icon, title, desc in steps:
        with st.container(border=True):
            c1, c2 = st.columns([1, 8])
            c1.markdown(f"# {icon}")
            c2.markdown(f"**{title}**")
            c2.markdown(desc)

st.divider()
st.caption("Job Application Bot · Powered by Claude AI · Built with Streamlit & Playwright")
