# Deployment Guide — Free Web App

## Overview
- **Frontend** → Netlify (free) — the React UI
- **Backend** → Render.com (free) — the Python API + browser automation
- **Database** → Supabase (free) — PostgreSQL

---

## Step 1 — Supabase (Database)

1. Go to **https://supabase.com** → Sign up (use GitHub)
2. Click **New Project** → name it `job-bot` → choose a region → Create
3. Wait ~2 minutes for it to provision
4. Go to **Settings → API** and copy:
   - **Project URL** (looks like `https://abcxyz.supabase.co`)
   - **anon public** key (long string starting with `eyJ`)
5. Go to **SQL Editor** (left sidebar) → click **New query** → paste and run:

```sql
CREATE TABLE resumes (
  id BIGSERIAL PRIMARY KEY,
  filename TEXT,
  file_path TEXT,
  raw_text TEXT,
  parsed_json TEXT,
  uploaded_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE job_listings (
  id BIGSERIAL PRIMARY KEY,
  source TEXT,
  external_id TEXT,
  title TEXT,
  company TEXT,
  location TEXT,
  salary_range TEXT,
  description TEXT,
  quick_apply BOOLEAN DEFAULT FALSE,
  apply_url TEXT,
  scraped_at TIMESTAMPTZ DEFAULT NOW(),
  UNIQUE(source, external_id)
);

CREATE TABLE applications (
  id BIGSERIAL PRIMARY KEY,
  job_id BIGINT REFERENCES job_listings(id),
  resume_id BIGINT REFERENCES resumes(id),
  qualification_score REAL,
  qualification_notes TEXT,
  cover_letter_text TEXT,
  cover_letter_path TEXT,
  status TEXT DEFAULT 'pending',
  error_message TEXT,
  applied_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE daily_limits (
  id BIGSERIAL PRIMARY KEY,
  date TEXT UNIQUE,
  applications_sent INTEGER DEFAULT 0
);
```

6. Click **Run** — you should see "Success"

---

## Step 2 — GitHub (needed for Render)

1. Go to **https://github.com** → sign up if you don't have an account
2. Click **+** (top right) → **New repository** → name it `job-bot` → Create
3. Open Command Prompt, navigate to your project:
```
cd "C:\Users\codyb\OneDrive\Documents\claude\job_bot"
```
4. Run these commands one by one:
```
git init
git add .
git commit -m "Initial commit"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/job-bot.git
git push -u origin main
```
(Replace `YOUR_USERNAME` with your GitHub username)

---

## Step 3 — Render.com (Backend)

1. Go to **https://render.com** → Sign up with GitHub
2. Click **New +** → **Web Service**
3. Connect your GitHub repo → select `job-bot`
4. Fill in the settings:
   - **Name:** `job-bot-api`
   - **Root Directory:** *(leave blank)*
   - **Build Command:** `pip install -r backend/requirements.txt && python -m playwright install chromium --with-deps`
   - **Start Command:** `uvicorn backend.main:app --host 0.0.0.0 --port $PORT`
   - **Instance Type:** Free
5. Scroll down to **Environment Variables** → add these:
   - `ANTHROPIC_API_KEY` = your Claude API key
   - `SUPABASE_URL` = your Supabase Project URL
   - `SUPABASE_KEY` = your Supabase anon key
   - `FRONTEND_URL` = *(leave blank for now, fill in after Netlify step)*
6. Click **Create Web Service**
7. Wait 5–10 minutes for the first build (it installs Chromium)
8. Once deployed, copy your Render URL (looks like `https://job-bot-api.onrender.com`)

---

## Step 4 — Netlify (Frontend)

1. Open Command Prompt, navigate to the frontend folder:
```
cd "C:\Users\codyb\OneDrive\Documents\claude\job_bot\frontend"
```
2. Install packages and build:
```
npm install
```
3. Create a `.env` file in the frontend folder:
```
echo VITE_API_URL=https://job-bot-api.onrender.com > .env
```
(Replace the URL with your actual Render URL from Step 3)

4. Build the app:
```
npm run build
```
5. Go to **https://netlify.com** → Sign up
6. Click **Add new site** → **Deploy manually**
7. Drag the `frontend/dist` folder into the Netlify upload area
8. Your site goes live instantly at a URL like `https://amazing-name-123.netlify.app`

---

## Step 5 — Final Connections

1. Go back to **Render** → your `job-bot-api` service → **Environment**
2. Add `FRONTEND_URL` = your Netlify URL (e.g. `https://amazing-name-123.netlify.app`)
3. Click **Save Changes** — Render will redeploy automatically

---

## You're live! 🎉

Open your Netlify URL in any browser. The flow:
1. **Setup** → upload resume, configure search
2. **Search** → run job search + AI qualification
3. **Review** → approve jobs, edit cover letters
4. **Apply** → one click to submit applications

---

## Notes

- **Render sleeps** after 15 min of no traffic — first visit takes ~30s to wake up. The dashboard shows a warning while it wakes.
- **Free limits:** Render = 750 hours/month, Supabase = 500MB database, Netlify = 100GB bandwidth
- **Updating the app:** Push changes to GitHub → Render redeploys automatically. For frontend changes, run `npm run build` and drag the new `dist` folder to Netlify again.
