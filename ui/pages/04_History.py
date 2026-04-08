import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from database.db_manager import DBManager
from database.models import ApplicationStatus

st.set_page_config(page_title="History — Job Bot", page_icon="📊", layout="wide")
st.title("📊 Application History")

db = DBManager()

# ── Summary Stats ──────────────────────────────────────────────────────────────

all_apps_jobs = db.list_applications_with_jobs()

if not all_apps_jobs:
    st.info("No applications yet. Run a job search to get started.")
    st.stop()

status_counts = {}
for a, j in all_apps_jobs:
    status_counts[a.status] = status_counts.get(a.status, 0) + 1

cols = st.columns(5)
labels = [
    ("Applied", ApplicationStatus.APPLIED, "✅"),
    ("Approved", ApplicationStatus.APPROVED, "👍"),
    ("Qualified", ApplicationStatus.QUALIFIED, "🟡"),
    ("Skipped", ApplicationStatus.SKIPPED, "⏭️"),
    ("Failed", ApplicationStatus.FAILED, "❌"),
]
for col, (label, status, icon) in zip(cols, labels):
    col.metric(f"{icon} {label}", status_counts.get(status, 0))


# ── Filters ────────────────────────────────────────────────────────────────────

st.divider()

col1, col2, col3 = st.columns(3)

with col1:
    status_filter = st.multiselect(
        "Filter by status",
        [s.value for s in ApplicationStatus],
        default=[],
    )
with col2:
    company_filter = st.text_input("Filter by company name")
with col3:
    date_range = st.selectbox("Date range", ["All time", "Today", "Last 7 days", "Last 30 days"])

# Apply filters
filtered = all_apps_jobs
if status_filter:
    filtered = [(a, j) for a, j in filtered if a.status.value in status_filter]
if company_filter:
    filtered = [(a, j) for a, j in filtered if company_filter.lower() in j.company.lower()]
if date_range != "All time":
    days = {"Today": 0, "Last 7 days": 7, "Last 30 days": 30}[date_range]
    cutoff = datetime.now() - timedelta(days=days)
    filtered = [(a, j) for a, j in filtered if a.created_at >= cutoff]


# ── Table ──────────────────────────────────────────────────────────────────────

st.write(f"Showing **{len(filtered)}** applications")

STATUS_EMOJI = {
    ApplicationStatus.APPLIED: "✅",
    ApplicationStatus.APPROVED: "👍",
    ApplicationStatus.QUALIFIED: "🟡",
    ApplicationStatus.SKIPPED: "⏭️",
    ApplicationStatus.FAILED: "❌",
    ApplicationStatus.MANUAL: "🖐️",
    ApplicationStatus.APPLYING: "⏳",
    ApplicationStatus.PENDING: "⚪",
}

for app, job in filtered:
    emoji = STATUS_EMOJI.get(app.status, "")
    with st.expander(
        f"{emoji} {job.title} @ {job.company} — {app.status.value.upper()} "
        f"({app.created_at.strftime('%b %d')})"
    ):
        col1, col2 = st.columns([2, 1])
        with col1:
            st.markdown(f"**Company:** {job.company}")
            st.markdown(f"**Location:** {job.location}")
            st.markdown(f"**Source:** {job.source}")
            if job.salary_range:
                st.markdown(f"**Salary:** {job.salary_range}")
            st.markdown(f"[View Job Listing]({job.apply_url})")
            if app.applied_at:
                st.markdown(f"**Applied at:** {app.applied_at.strftime('%b %d, %Y %H:%M')}")
            if app.error_message:
                st.error(f"Error: {app.error_message}")

        with col2:
            if app.qualification_score is not None:
                st.metric("Match Score", f"{app.qualification_score:.0%}")

        if app.qualification_notes:
            try:
                notes = json.loads(app.qualification_notes)
                with st.expander("AI Analysis"):
                    st.write(notes.get("reasoning", ""))
                    if notes.get("matching_skills"):
                        st.markdown("**Matching:** " + ", ".join(notes["matching_skills"]))
                    if notes.get("missing_skills"):
                        st.markdown("**Missing:** " + ", ".join(notes["missing_skills"]))
            except Exception:
                pass

        if app.cover_letter_text:
            with st.expander("Cover Letter"):
                st.text(app.cover_letter_text)

        # Allow re-approval of skipped/failed jobs
        if app.status in (ApplicationStatus.SKIPPED, ApplicationStatus.FAILED):
            if st.button("Re-approve this job", key=f"reapprove_{app.id}"):
                from database.models import ApplicationStatus as AS
                db.update_status(app.id, AS.APPROVED)
                st.success("Moved to Approved!")
                st.rerun()
