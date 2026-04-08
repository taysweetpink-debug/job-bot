import asyncio
import json
import sys
from pathlib import Path

import streamlit as st
import yaml

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from applicators.indeed_applicator import IndeedApplicator
from applicators.ziprecruiter_applicator import ZipRecruiterApplicator
from core.ai_client import AIClient
from database.db_manager import DBManager
from database.models import ApplicationStatus
from scrapers.base_scraper import create_browser_context

st.set_page_config(page_title="Review — Job Bot", page_icon="✅", layout="wide")
st.title("✅ Review & Apply")

db = DBManager()
config_path = Path(__file__).parent.parent.parent / "config.yaml"
with open(config_path) as f:
    config = yaml.safe_load(f)

resume = db.get_latest_resume()
if not resume:
    st.error("No resume found. Go to **Setup** first.")
    st.stop()


# ── Tabs ───────────────────────────────────────────────────────────────────────

tab_qualified, tab_approved, tab_skipped = st.tabs(["Qualified", "Approved", "Skipped"])


def score_badge(score: float) -> str:
    if score >= 0.85:
        return f"🟢 {score:.0%}"
    elif score >= 0.70:
        return f"🟡 {score:.0%}"
    else:
        return f"🔴 {score:.0%}"


def render_job_card(app, job, show_approve_btn: bool = True, show_apply_btn: bool = False):
    with st.container(border=True):
        col1, col2 = st.columns([3, 1])
        with col1:
            st.markdown(f"### {job.title}")
            st.markdown(f"**{job.company}** · {job.location}")
            if job.salary_range:
                st.markdown(f"💰 {job.salary_range}")
            st.markdown(f"Source: `{job.source}` · {'⚡ Quick Apply' if job.quick_apply else '🔗 External'}")
            st.markdown(f"[View Job]({job.apply_url})")
        with col2:
            st.markdown(f"**Match Score**")
            st.markdown(f"## {score_badge(app.qualification_score or 0)}")

        # AI reasoning
        if app.qualification_notes:
            notes = json.loads(app.qualification_notes)
            with st.expander("AI Analysis"):
                st.write(notes.get("reasoning", ""))
                if notes.get("matching_skills"):
                    st.markdown("**Matching skills:** " + ", ".join(notes["matching_skills"]))
                if notes.get("missing_skills"):
                    st.markdown("**Missing skills:** " + ", ".join(notes["missing_skills"]))

        # Cover letter
        cl_key = f"cl_{app.id}"
        if cl_key not in st.session_state:
            st.session_state[cl_key] = app.cover_letter_text or ""

        with st.expander("Cover Letter (editable)"):
            edited_cl = st.text_area(
                "Cover letter",
                value=st.session_state[cl_key],
                height=300,
                key=f"cl_text_{app.id}",
                label_visibility="collapsed",
            )
            if edited_cl != st.session_state[cl_key]:
                st.session_state[cl_key] = edited_cl
                db.update_cover_letter(app.id, edited_cl, app.cover_letter_path or "")
                st.toast("Cover letter updated!")

        # Action buttons
        btn_col1, btn_col2, btn_col3 = st.columns([1, 1, 2])
        with btn_col1:
            if show_approve_btn and st.button("✅ Approve", key=f"approve_{app.id}"):
                db.update_status(app.id, ApplicationStatus.APPROVED)
                st.rerun()
        with btn_col2:
            if st.button("❌ Skip", key=f"skip_{app.id}"):
                db.update_status(app.id, ApplicationStatus.SKIPPED)
                st.rerun()
        with btn_col3:
            if show_apply_btn and st.button("🚀 Apply Now", key=f"apply_{app.id}", type="primary"):
                st.session_state[f"apply_single_{app.id}"] = True
                st.rerun()


# ── Qualified Tab ──────────────────────────────────────────────────────────────

with tab_qualified:
    qualified = db.list_applications_with_jobs(ApplicationStatus.QUALIFIED)
    if not qualified:
        st.info("No qualified jobs yet. Run the job search on the **Search** page.")
    else:
        st.write(f"**{len(qualified)}** jobs qualify for your profile. Review and approve below.")
        if st.button("✅ Approve All", type="primary"):
            for app, job in qualified:
                db.update_status(app.id, ApplicationStatus.APPROVED)
            st.success(f"Approved {len(qualified)} jobs!")
            st.rerun()

        for app, job in qualified:
            render_job_card(app, job, show_approve_btn=True)


# ── Approved Tab ───────────────────────────────────────────────────────────────

with tab_approved:
    approved = db.list_applications_with_jobs(ApplicationStatus.APPROVED)
    if not approved:
        st.info("No approved jobs. Approve jobs from the Qualified tab.")
    else:
        st.write(f"**{len(approved)}** jobs approved and ready to apply.")

        daily_count = db.applications_today()
        daily_limit = config["rate_limiting"]["max_applications_per_day"]
        remaining = daily_limit - daily_count

        st.info(f"Daily applications: **{daily_count}/{daily_limit}** ({remaining} remaining today)")

        if remaining <= 0:
            st.warning("Daily application limit reached. Come back tomorrow!")
        else:
            can_apply = min(len(approved), remaining)
            if st.button(f"🚀 Apply to All Approved ({can_apply} jobs)", type="primary"):
                st.session_state["run_bulk_apply"] = True
                st.rerun()

        for app, job in approved:
            render_job_card(app, job, show_approve_btn=False, show_apply_btn=True)

    # ── Bulk Apply Runner ──────────────────────────────────────────────────────

    if st.session_state.get("run_bulk_apply"):
        st.session_state.pop("run_bulk_apply")
        approved_fresh = db.list_applications_with_jobs(ApplicationStatus.APPROVED)
        daily_limit = config["rate_limiting"]["max_applications_per_day"]
        remaining = daily_limit - db.applications_today()
        to_apply = approved_fresh[:remaining]

        log_container = st.empty()
        progress_bar = st.progress(0)
        log_lines = []

        def log(msg):
            log_lines.append(msg)
            log_container.code("\n".join(log_lines[-25:]))

        async def run_applications():
            ai_client = AIClient()
            from playwright.async_api import async_playwright
            async with async_playwright() as pw:
                context = await create_browser_context(pw, headless=False)
                page = await context.new_page()

                for i, (app, job) in enumerate(to_apply):
                    log(f"[{i+1}/{len(to_apply)}] Applying: {job.title} at {job.company}...")

                    if job.source == "indeed":
                        applicator = IndeedApplicator(page, ai_client, db, config["application"])
                    elif job.source == "ziprecruiter":
                        applicator = ZipRecruiterApplicator(page, ai_client, db, config["application"])
                    else:
                        log(f"  Unsupported source: {job.source}")
                        continue

                    status = await applicator.apply(app, job, resume)
                    db.update_status(app.id, status)
                    db.increment_daily_count()
                    log(f"  → {status.value}")
                    progress_bar.progress((i + 1) / len(to_apply))

                    # Delay between applications
                    import random
                    import asyncio as _asyncio
                    from utils.rate_limiter import human_delay as _hd
                    await _hd(
                        config["rate_limiting"]["min_delay_s"],
                        config["rate_limiting"]["max_delay_s"],
                    )

                await context.close()

        with st.spinner("Applying to jobs..."):
            asyncio.run(run_applications())

        st.success("Batch apply complete! Check History for results.")
        st.rerun()

    # ── Single apply ────────────────────────────────────────────────────────────

    for app, job in (approved if approved else []):
        if st.session_state.get(f"apply_single_{app.id}"):
            st.session_state.pop(f"apply_single_{app.id}")

            async def apply_one(a=app, j=job):
                ai_client = AIClient()
                from playwright.async_api import async_playwright
                async with async_playwright() as pw:
                    context = await create_browser_context(pw, headless=False)
                    page = await context.new_page()
                    if j.source == "indeed":
                        applicator = IndeedApplicator(page, ai_client, db, config["application"])
                    else:
                        applicator = ZipRecruiterApplicator(page, ai_client, db, config["application"])
                    status = await applicator.apply(a, j, resume)
                    db.update_status(a.id, status)
                    db.increment_daily_count()
                    await context.close()
                    return status

            with st.spinner(f"Applying to {job.title} at {job.company}..."):
                result = asyncio.run(apply_one())
            if result == ApplicationStatus.APPLIED:
                st.success("Application submitted!")
            elif result == ApplicationStatus.MANUAL:
                st.warning("This job requires manual application — opening browser.")
            else:
                st.error(f"Application failed: {result.value}")
            st.rerun()


# ── Skipped Tab ────────────────────────────────────────────────────────────────

with tab_skipped:
    skipped = db.list_applications_with_jobs(ApplicationStatus.SKIPPED)
    if not skipped:
        st.info("No skipped jobs.")
    else:
        st.write(f"**{len(skipped)}** skipped jobs.")
        for app, job in skipped:
            render_job_card(app, job, show_approve_btn=True, show_apply_btn=False)
