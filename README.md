# Job Application Bot

Automatically search for jobs on **Indeed** and **ZipRecruiter**, qualify them with AI, generate personalized cover letters, and submit applications.

## Setup

### 1. Install dependencies

```bash
pip install -r requirements.txt
playwright install chromium
```

### 2. Get an Anthropic API key

1. Go to https://console.anthropic.com
2. Create an account and generate an API key
3. Copy `.env.example` to `.env`:
   ```bash
   cp .env.example .env
   ```
4. Open `.env` and replace `your_api_key_here` with your actual key

### 3. Run the app

```bash
streamlit run app.py
```

The app opens in your browser at http://localhost:8501

## First Run

1. **Setup page** — Upload your resume (PDF or DOCX) and configure your job search
2. On first search, a browser window opens — **log in to Indeed and/or ZipRecruiter manually**
3. The session is saved so you only need to log in once

## Configuration

Edit `config.yaml` to customize:

- `search.job_titles` — List of job titles to search
- `search.location` — Location (use "Remote" for remote jobs)
- `search.salary_min` — Minimum salary filter
- `ai.qualification_threshold` — Score threshold (0.0–1.0) for qualifying jobs
- `application.auto_apply` — Set to `true` to apply without reviewing each job
- `rate_limiting.max_applications_per_day` — Daily application limit (default: 20)

## Modes

**Review Mode** (default): See each matched job and its AI-generated cover letter before applying. Approve or skip individually.

**Auto-apply Mode**: Toggle "Auto-apply mode" in the Search page sidebar. The bot qualifies and applies to all matching jobs automatically without any review step.

## Notes

- The bot uses a real browser (Chromium) with your login session to avoid bot detection
- Applications are rate-limited with human-like delays between submissions
- Jobs that require complex external forms are flagged as `manual` for you to apply yourself
- All applications are tracked in `data/job_bot.db`
