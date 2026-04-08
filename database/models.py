from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional


class ApplicationStatus(str, Enum):
    PENDING = "pending"       # scraped, not yet scored
    QUALIFIED = "qualified"   # AI score >= threshold, cover letter ready
    SKIPPED = "skipped"       # low score or user rejected
    APPROVED = "approved"     # user approved in review UI
    APPLYING = "applying"     # Playwright currently running
    APPLIED = "applied"       # submission confirmed
    FAILED = "failed"         # automation error
    MANUAL = "manual"         # complex form, flagged for user to apply manually


@dataclass
class Resume:
    id: int
    filename: str
    file_path: str
    raw_text: str
    parsed_json: str          # JSON blob: skills, experience, education, etc.
    uploaded_at: datetime


@dataclass
class JobListing:
    id: int
    source: str               # "indeed" | "ziprecruiter"
    external_id: str          # platform's own job ID (dedup key)
    title: str
    company: str
    location: str
    salary_range: Optional[str]
    description: str
    quick_apply: bool         # supports in-platform quick apply
    apply_url: str
    scraped_at: datetime


@dataclass
class Application:
    id: int
    job_id: int
    resume_id: int
    qualification_score: Optional[float]
    qualification_notes: Optional[str]   # JSON with reasoning + missing skills
    cover_letter_text: Optional[str]
    cover_letter_path: Optional[str]
    status: ApplicationStatus
    error_message: Optional[str]
    applied_at: Optional[datetime]
    created_at: datetime
