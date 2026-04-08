import json
import os
import sys
from pathlib import Path

import streamlit as st
import yaml
from dotenv import load_dotenv

# Ensure project root is on path
ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT))

load_dotenv(ROOT / ".env")

from core.ai_client import AIClient
from core.resume_parser import process_resume
from database.db_manager import DBManager
from utils.file_helpers import save_uploaded_file

st.set_page_config(page_title="Setup — Job Bot", page_icon="📄", layout="wide")

db = DBManager()
config_path = ROOT / "config.yaml"
with open(config_path) as f:
    config = yaml.safe_load(f)

# ── Header ────────────────────────────────────────────────────────────────────

st.title("📄 Setup")

# Quick status bar
api_ok = bool(os.getenv("ANTHROPIC_API_KEY", "").strip()) and not os.getenv("ANTHROPIC_API_KEY", "").startswith("your_")
resume = db.get_latest_resume()
resume_ok = resume is not None

c1, c2 = st.columns(2)
c1.metric("API Key", "✅ Ready" if api_ok else "❌ Missing")
c2.metric("Resume", f"✅ {resume.filename}" if resume_ok else "❌ Not uploaded")

st.divider()

# ── Tabs ──────────────────────────────────────────────────────────────────────

tab_resume, tab_search, tab_advanced, tab_apikey = st.tabs([
    "📄 Resume", "🔍 Search Settings", "⚙️ Advanced", "🔑 API Key"
])


# ══════════════════════════════════════════════════════════════════════════════
# TAB 1: RESUME
# ══════════════════════════════════════════════════════════════════════════════

with tab_resume:
    st.subheader("Upload Your Resume")
    st.caption("Supports PDF and DOCX. Your resume is parsed by AI to extract skills, experience, and education.")

    uploaded_file = st.file_uploader(
        "Drag and drop your resume here",
        type=["pdf", "docx", "doc"],
        label_visibility="collapsed",
    )

    if uploaded_file:
        st.info(f"File ready: **{uploaded_file.name}** ({uploaded_file.size // 1024} KB)")

        if not api_ok:
            st.error("Add your API key (the **API Key** tab) before parsing.")
        else:
            if st.button("Parse Resume with AI", type="primary", use_container_width=True):
                with st.status("Processing your resume...", expanded=True) as status:
                    try:
                        st.write("Saving file...")
                        file_path = save_uploaded_file(uploaded_file)
                        st.write(f"Saved to `{file_path}`")

                        st.write("Extracting text...")
                        ai_client = AIClient()
                        raw_text, parsed_json = process_resume(str(file_path), ai_client)
                        parsed = json.loads(parsed_json)

                        st.write("Saving to database...")
                        db.save_resume(
                            filename=uploaded_file.name,
                            file_path=str(file_path),
                            raw_text=raw_text,
                            parsed_json=parsed_json,
                        )
                        status.update(label="Resume parsed successfully!", state="complete")
                        st.session_state["parsed_resume"] = parsed
                        st.rerun()
                    except Exception as e:
                        status.update(label="Failed", state="error")
                        st.error(f"Error: {e}")
                        st.code(str(e))

    # ── Resume Preview ────────────────────────────────────────────────────────

    current_resume = db.get_latest_resume()
    if current_resume:
        parsed = json.loads(current_resume.parsed_json)
        st.divider()
        st.subheader(f"Current Resume: {current_resume.filename}")

        # Profile card
        col1, col2, col3 = st.columns(3)
        col1.markdown(f"**Name:** {parsed.get('name', 'N/A')}")
        col2.markdown(f"**Email:** {parsed.get('email', 'N/A')}")
        col3.markdown(f"**Experience:** {parsed.get('years_of_experience', '?')} years")

        # Skills with edit capability
        st.markdown("**Skills**")
        skills = parsed.get("skills", [])
        skills_str = st.text_area(
            "Edit skills (one per line)",
            value="\n".join(skills),
            height=150,
            help="You can add or remove skills. Click Save to update.",
        )
        if st.button("Save Skills"):
            new_skills = [s.strip() for s in skills_str.splitlines() if s.strip()]
            parsed["skills"] = new_skills
            import sqlite3
            with db._conn() as conn:
                conn.execute(
                    "UPDATE resumes SET parsed_json=? WHERE id=?",
                    (json.dumps(parsed), current_resume.id),
                )
            st.success(f"Updated! {len(new_skills)} skills saved.")

        # Experience
        with st.expander("Work Experience"):
            for exp in parsed.get("experience", []):
                st.markdown(f"**{exp.get('title')}** at {exp.get('company')} ({exp.get('start_date','?')} – {exp.get('end_date','?')})")
                for b in exp.get("bullets", [])[:3]:
                    st.markdown(f"- {b}")

        # Education
        with st.expander("Education"):
            for edu in parsed.get("education", []):
                st.markdown(f"**{edu.get('degree')}** — {edu.get('school')} ({edu.get('graduation_year', '')})")

        # Raw JSON for power users
        with st.expander("Raw parsed data (JSON)"):
            st.json(parsed)


# ══════════════════════════════════════════════════════════════════════════════
# TAB 2: SEARCH SETTINGS
# ══════════════════════════════════════════════════════════════════════════════

with tab_search:
    st.subheader("What jobs should the bot look for?")

    col1, col2 = st.columns(2)

    with col1:
        job_titles_raw = st.text_area(
            "Job titles (one per line)",
            value="\n".join(config["search"]["job_titles"]),
            height=130,
            help="The bot will search for each title separately.",
        )

        location = st.text_input(
            "Location",
            value=config["search"]["location"],
            help='Use "Remote" for remote-only jobs, or a city like "Austin, TX"',
        )

        salary_min = st.number_input(
            "Minimum salary ($)",
            value=config["search"].get("salary_min", 0),
            step=5000,
            min_value=0,
        )

        sources = st.multiselect(
            "Job boards",
            ["indeed", "ziprecruiter"],
            default=config["search"]["sources"],
        )

    with col2:
        max_jobs = st.slider(
            "Max jobs to scrape per run",
            5, 100, config["search"]["max_jobs_per_run"],
            help="Higher = more coverage but slower.",
        )

        threshold = st.slider(
            "Qualification score threshold",
            0.0, 1.0, config["ai"]["qualification_threshold"], 0.05,
            help="Jobs scoring above this are marked Qualified. 0.70 is a good starting point.",
        )

        tone = st.selectbox(
            "Cover letter tone",
            ["professional", "conversational", "enthusiastic"],
            index=["professional", "conversational", "enthusiastic"].index(
                config["ai"].get("cover_letter_tone", "professional")
            ),
        )

        require_quick = st.checkbox(
            "Only target Easy Apply / 1-Click Apply",
            value=config["search"]["require_quick_apply"],
            help="Recommended — these jobs can be submitted fully automatically.",
        )

        auto_apply = st.checkbox(
            "Auto-apply mode (no review step)",
            value=config["application"]["auto_apply"],
            help="The bot applies to all qualified jobs without asking you first.",
        )

    if auto_apply:
        st.warning("Auto-apply is ON — the bot will submit applications without your review. Make sure your resume and settings look good first.")

    if st.button("Save Search Settings", type="primary", use_container_width=True):
        config["search"]["job_titles"] = [t.strip() for t in job_titles_raw.splitlines() if t.strip()]
        config["search"]["location"] = location
        config["search"]["salary_min"] = int(salary_min)
        config["search"]["max_jobs_per_run"] = max_jobs
        config["search"]["require_quick_apply"] = require_quick
        config["search"]["sources"] = sources
        config["ai"]["qualification_threshold"] = threshold
        config["ai"]["cover_letter_tone"] = tone
        config["application"]["auto_apply"] = auto_apply
        with open(config_path, "w") as f:
            yaml.dump(config, f, default_flow_style=False)
        st.success("Settings saved!")


# ══════════════════════════════════════════════════════════════════════════════
# TAB 3: ADVANCED
# ══════════════════════════════════════════════════════════════════════════════

with tab_advanced:
    st.subheader("Application Preferences")

    col1, col2 = st.columns(2)
    with col1:
        work_authorized = st.checkbox(
            "I am authorized to work in the US",
            value=config["application"]["work_authorized"],
        )
        require_sponsorship = st.checkbox(
            "I require visa sponsorship",
            value=config["application"]["require_sponsorship"],
        )
        max_per_day = st.number_input(
            "Max applications per day",
            value=config["rate_limiting"]["max_applications_per_day"],
            min_value=1, max_value=100, step=5,
            help="Keeps your account safe. Recommended: 20 or fewer.",
        )

    with col2:
        min_delay = st.number_input(
            "Min delay between applications (seconds)",
            value=config["rate_limiting"]["min_delay_s"],
            min_value=1.0, step=0.5,
        )
        max_delay = st.number_input(
            "Max delay between applications (seconds)",
            value=config["rate_limiting"]["max_delay_s"],
            min_value=2.0, step=0.5,
        )

    st.divider()
    st.subheader("Company Blacklist")
    st.caption("The bot will never apply to these companies.")

    blacklist = config.get("blacklist", {}).get("companies", [])
    blacklist_raw = st.text_area(
        "Companies to skip (one per line)",
        value="\n".join(blacklist),
        height=120,
        placeholder="e.g.\nAcme Corp\nShady Recruiter LLC",
    )

    st.divider()
    st.subheader("Required Keywords")
    st.caption("Job descriptions must contain at least one of these words to be considered.")

    required_kw = config.get("filters", {}).get("required_keywords", [])
    required_kw_raw = st.text_area(
        "Required keywords (one per line)",
        value="\n".join(required_kw),
        height=100,
        placeholder="e.g.\nPython\nRemote\nFull-time",
    )

    if st.button("Save Advanced Settings", type="primary", use_container_width=True):
        config["application"]["work_authorized"] = work_authorized
        config["application"]["require_sponsorship"] = require_sponsorship
        config["rate_limiting"]["max_applications_per_day"] = int(max_per_day)
        config["rate_limiting"]["min_delay_s"] = float(min_delay)
        config["rate_limiting"]["max_delay_s"] = float(max_delay)
        config["blacklist"] = {"companies": [c.strip() for c in blacklist_raw.splitlines() if c.strip()]}
        config["filters"] = {"required_keywords": [k.strip() for k in required_kw_raw.splitlines() if k.strip()]}
        with open(config_path, "w") as f:
            yaml.dump(config, f, default_flow_style=False)
        st.success("Advanced settings saved!")


# ══════════════════════════════════════════════════════════════════════════════
# TAB 4: API KEY
# ══════════════════════════════════════════════════════════════════════════════

with tab_apikey:
    st.subheader("Anthropic API Key")

    if api_ok:
        masked = os.getenv("ANTHROPIC_API_KEY", "")[:12] + "..." + os.getenv("ANTHROPIC_API_KEY", "")[-4:]
        st.success(f"API key is configured: `{masked}`")
        st.caption("To replace it, paste a new key below.")
    else:
        st.error("No API key found.")
        st.markdown(
            "**How to get one:**\n"
            "1. Go to https://console.anthropic.com\n"
            "2. Sign up / log in\n"
            "3. Click **API Keys** → **Create Key**\n"
            "4. Copy the key and paste it below"
        )

    new_key = st.text_input("Paste API key here", type="password", placeholder="sk-ant-...")
    if new_key and st.button("Save API Key", type="primary"):
        env_path = ROOT / ".env"
        env_path.write_text(f"ANTHROPIC_API_KEY={new_key.strip()}\n")
        st.success("Saved! Restart the app for it to take effect.")
        st.info("Restart: press Ctrl+C in Command Prompt, then run `python -m streamlit run app.py` again.")
