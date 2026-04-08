import json
from pathlib import Path

from core.ai_client import AIClient
from database.models import JobListing
from utils.file_helpers import save_cover_letter
from utils.logger import get_logger

log = get_logger(__name__)

COVER_LETTER_SYSTEM = """You are an expert career coach and professional writer. Write a compelling, personalized cover letter for a job application.

Structure (3 paragraphs, plain text, NO placeholders like [Your Name]):
1. Strong opening: Express genuine enthusiasm for the specific role and company. Reference something specific about the company or role.
2. Value proposition: Highlight 2–3 concrete achievements/skills from the resume that directly match the job requirements. Be specific — use numbers and outcomes where possible.
3. Closing: Brief call to action, express eagerness to discuss further, professional sign-off.

Tone: {tone}
Length: 250–350 words
Format: Plain text only. No markdown. No header/address block. Start directly with "Dear Hiring Team," or similar."""


def generate_cover_letter(
    resume_parsed: dict,
    job: JobListing,
    ai_client: AIClient,
    tone: str = "professional",
) -> str:
    """Generate a tailored cover letter for the given job."""
    log.info(f"Generating cover letter for {job.title} at {job.company}")

    # Build a focused resume summary
    top_experience = resume_parsed.get("experience", [])[:3]
    skills = resume_parsed.get("skills", [])[:15]

    resume_context = (
        f"Candidate: {resume_parsed.get('name', 'Applicant')}\n"
        f"Summary: {resume_parsed.get('summary', '')}\n"
        f"Key Skills: {', '.join(skills)}\n"
        f"Years of Experience: {resume_parsed.get('years_of_experience', 'N/A')}\n"
        f"Recent Experience:\n"
    )
    for exp in top_experience:
        bullets = exp.get("bullets", [])[:3]
        resume_context += (
            f"  - {exp.get('title')} at {exp.get('company')} ({exp.get('start_date','?')} – {exp.get('end_date','?')})\n"
        )
        for b in bullets:
            resume_context += f"    • {b}\n"

    # Extract key requirements from job description (first 2000 chars)
    job_desc_excerpt = job.description[:2000]

    system = COVER_LETTER_SYSTEM.format(tone=tone)
    user_prompt = (
        f"Role: {job.title}\n"
        f"Company: {job.company}\n"
        f"Location: {job.location}\n\n"
        f"Job Description:\n{job_desc_excerpt}\n\n"
        f"Resume:\n{resume_context}"
    )

    cover_letter = ai_client.complete(system=system, user=user_prompt, max_tokens=600)
    return cover_letter.strip()


def generate_and_save_cover_letter(
    resume_parsed: dict,
    job: JobListing,
    ai_client: AIClient,
    tone: str = "professional",
) -> tuple[str, str]:
    """
    Generate cover letter and save to disk.
    Returns (cover_letter_text, file_path_str).
    """
    text = generate_cover_letter(resume_parsed, job, ai_client, tone)
    path = save_cover_letter(text, job.company, job.title)
    return text, str(path)
