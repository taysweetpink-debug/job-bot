import sqlite3
import json
from datetime import datetime, date
from pathlib import Path
from typing import Optional
from contextlib import contextmanager

from database.models import Resume, JobListing, Application, ApplicationStatus

DB_PATH = Path(__file__).parent.parent / "data" / "job_bot.db"


def _row_to_resume(row) -> Resume:
    return Resume(
        id=row[0], filename=row[1], file_path=row[2],
        raw_text=row[3], parsed_json=row[4],
        uploaded_at=datetime.fromisoformat(row[5]),
    )


def _row_to_job(row) -> JobListing:
    return JobListing(
        id=row[0], source=row[1], external_id=row[2],
        title=row[3], company=row[4], location=row[5],
        salary_range=row[6], description=row[7],
        quick_apply=bool(row[8]), apply_url=row[9],
        scraped_at=datetime.fromisoformat(row[10]),
    )


def _row_to_application(row) -> Application:
    return Application(
        id=row[0], job_id=row[1], resume_id=row[2],
        qualification_score=row[3], qualification_notes=row[4],
        cover_letter_text=row[5], cover_letter_path=row[6],
        status=ApplicationStatus(row[7]), error_message=row[8],
        applied_at=datetime.fromisoformat(row[9]) if row[9] else None,
        created_at=datetime.fromisoformat(row[10]),
    )


class DBManager:
    def __init__(self, db_path: Path = DB_PATH):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def _conn(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_schema(self):
        with self._conn() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS resumes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    filename TEXT NOT NULL,
                    file_path TEXT NOT NULL,
                    raw_text TEXT NOT NULL,
                    parsed_json TEXT NOT NULL,
                    uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS job_listings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source TEXT NOT NULL,
                    external_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    company TEXT NOT NULL,
                    location TEXT,
                    salary_range TEXT,
                    description TEXT NOT NULL,
                    quick_apply INTEGER DEFAULT 0,
                    apply_url TEXT NOT NULL,
                    scraped_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(source, external_id)
                );

                CREATE TABLE IF NOT EXISTS applications (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    job_id INTEGER NOT NULL REFERENCES job_listings(id),
                    resume_id INTEGER NOT NULL REFERENCES resumes(id),
                    qualification_score REAL,
                    qualification_notes TEXT,
                    cover_letter_text TEXT,
                    cover_letter_path TEXT,
                    status TEXT NOT NULL DEFAULT 'pending',
                    error_message TEXT,
                    applied_at TIMESTAMP,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS daily_limits (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    date TEXT NOT NULL UNIQUE,
                    applications_sent INTEGER DEFAULT 0
                );
            """)

    # ── Resumes ──────────────────────────────────────────────────────────────

    def save_resume(self, filename: str, file_path: str, raw_text: str, parsed_json: str) -> Resume:
        with self._conn() as conn:
            cur = conn.execute(
                "INSERT INTO resumes (filename, file_path, raw_text, parsed_json) VALUES (?,?,?,?)",
                (filename, file_path, raw_text, parsed_json),
            )
            return self.get_resume(cur.lastrowid)

    def get_resume(self, resume_id: int) -> Optional[Resume]:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM resumes WHERE id=?", (resume_id,)).fetchone()
            return _row_to_resume(row) if row else None

    def get_latest_resume(self) -> Optional[Resume]:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM resumes ORDER BY uploaded_at DESC LIMIT 1").fetchone()
            return _row_to_resume(row) if row else None

    def list_resumes(self) -> list[Resume]:
        with self._conn() as conn:
            rows = conn.execute("SELECT * FROM resumes ORDER BY uploaded_at DESC").fetchall()
            return [_row_to_resume(r) for r in rows]

    # ── Job Listings ─────────────────────────────────────────────────────────

    def insert_job(self, job: JobListing) -> Optional[int]:
        """Insert job, return new ID or None if duplicate."""
        with self._conn() as conn:
            try:
                cur = conn.execute(
                    """INSERT INTO job_listings
                       (source, external_id, title, company, location, salary_range,
                        description, quick_apply, apply_url)
                       VALUES (?,?,?,?,?,?,?,?,?)""",
                    (job.source, job.external_id, job.title, job.company, job.location,
                     job.salary_range, job.description, int(job.quick_apply), job.apply_url),
                )
                return cur.lastrowid
            except sqlite3.IntegrityError:
                return None  # duplicate

    def bulk_insert_jobs(self, jobs: list[JobListing]) -> int:
        """Returns count of newly inserted jobs."""
        inserted = 0
        for job in jobs:
            if self.insert_job(job) is not None:
                inserted += 1
        return inserted

    def get_job(self, job_id: int) -> Optional[JobListing]:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM job_listings WHERE id=?", (job_id,)).fetchone()
            return _row_to_job(row) if row else None

    def list_jobs_without_application(self) -> list[JobListing]:
        with self._conn() as conn:
            rows = conn.execute("""
                SELECT j.* FROM job_listings j
                LEFT JOIN applications a ON a.job_id = j.id
                WHERE a.id IS NULL
                ORDER BY j.scraped_at DESC
            """).fetchall()
            return [_row_to_job(r) for r in rows]

    # ── Applications ─────────────────────────────────────────────────────────

    def create_application(self, job_id: int, resume_id: int) -> Application:
        with self._conn() as conn:
            cur = conn.execute(
                "INSERT INTO applications (job_id, resume_id) VALUES (?,?)",
                (job_id, resume_id),
            )
            return self.get_application(cur.lastrowid)

    def get_application(self, app_id: int) -> Optional[Application]:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM applications WHERE id=?", (app_id,)).fetchone()
            return _row_to_application(tuple(row)) if row else None

    def get_application_by_job(self, job_id: int) -> Optional[Application]:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM applications WHERE job_id=? ORDER BY created_at DESC LIMIT 1",
                (job_id,),
            ).fetchone()
            return _row_to_application(tuple(row)) if row else None

    def update_qualification(self, app_id: int, score: float, notes: str, status: ApplicationStatus):
        with self._conn() as conn:
            conn.execute(
                "UPDATE applications SET qualification_score=?, qualification_notes=?, status=? WHERE id=?",
                (score, notes, status.value, app_id),
            )

    def update_cover_letter(self, app_id: int, text: str, path: str):
        with self._conn() as conn:
            conn.execute(
                "UPDATE applications SET cover_letter_text=?, cover_letter_path=? WHERE id=?",
                (text, path, app_id),
            )

    def update_status(self, app_id: int, status: ApplicationStatus, error: str = None):
        with self._conn() as conn:
            if status == ApplicationStatus.APPLIED:
                conn.execute(
                    "UPDATE applications SET status=?, applied_at=CURRENT_TIMESTAMP WHERE id=?",
                    (status.value, app_id),
                )
            else:
                conn.execute(
                    "UPDATE applications SET status=?, error_message=? WHERE id=?",
                    (status.value, error, app_id),
                )

    def list_applications(self, status: ApplicationStatus = None) -> list[Application]:
        with self._conn() as conn:
            if status:
                rows = conn.execute(
                    "SELECT * FROM applications WHERE status=? ORDER BY created_at DESC",
                    (status.value,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM applications ORDER BY created_at DESC"
                ).fetchall()
            return [_row_to_application(tuple(r)) for r in rows]

    def list_applications_with_jobs(self, status: ApplicationStatus = None) -> list[tuple[Application, JobListing]]:
        with self._conn() as conn:
            query = """
                SELECT a.*, j.source, j.external_id, j.title, j.company, j.location,
                       j.salary_range, j.description, j.quick_apply, j.apply_url, j.scraped_at
                FROM applications a
                JOIN job_listings j ON j.id = a.job_id
            """
            params = ()
            if status:
                query += " WHERE a.status=?"
                params = (status.value,)
            query += " ORDER BY a.created_at DESC"
            rows = conn.execute(query, params).fetchall()
            result = []
            for r in rows:
                r = tuple(r)
                app = _row_to_application(r[:11])
                job = JobListing(
                    id=app.job_id, source=r[11], external_id=r[12],
                    title=r[13], company=r[14], location=r[15],
                    salary_range=r[16], description=r[17],
                    quick_apply=bool(r[18]), apply_url=r[19],
                    scraped_at=datetime.fromisoformat(r[20]),
                )
                result.append((app, job))
            return result

    # ── Daily Limits ─────────────────────────────────────────────────────────

    def applications_today(self) -> int:
        today = date.today().isoformat()
        with self._conn() as conn:
            row = conn.execute(
                "SELECT applications_sent FROM daily_limits WHERE date=?", (today,)
            ).fetchone()
            return row[0] if row else 0

    def increment_daily_count(self):
        today = date.today().isoformat()
        with self._conn() as conn:
            conn.execute("""
                INSERT INTO daily_limits (date, applications_sent) VALUES (?, 1)
                ON CONFLICT(date) DO UPDATE SET applications_sent = applications_sent + 1
            """, (today,))
