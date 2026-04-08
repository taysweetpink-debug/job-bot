import json

from core.ai_client import AIClient
from database.models import JobListing
from utils.logger import get_logger
from utils.rate_limiter import human_delay_sync

log = get_logger(__name__)

QUALIFY_SYSTEM = """You are an expert recruiter and hiring manager. Given a candidate's resume and a job description, evaluate how well the candidate matches the role.

Score the match from 0.0 to 1.0:
- 0.9–1.0: Excellent match, candidate exceeds requirements
- 0.7–0.89: Good match, candidate meets most requirements
- 0.5–0.69: Partial match, some key requirements missing
- Below 0.5: Poor match, significant gaps

Return exactly this JSON:
{
  "score": 0.82,
  "reasoning": "Candidate has 5 years of Python experience matching the 3+ year requirement. Strong background in REST APIs and cloud infrastructure. Missing: Kubernetes experience mentioned as required.",
  "matching_skills": ["Python", "REST APIs", "AWS"],
  "missing_skills": ["Kubernetes", "Go"]
}"""


def score_job_qualification(
    resume_parsed: dict,
    job: JobListing,
    ai_client: AIClient,
) -> tuple[float, str]:
    """
    Score how well the candidate matches a job.
    Returns (score: float 0–1, notes_json: str).
    """
    resume_summary = json.dumps({
        "name": resume_parsed.get("name"),
        "years_of_experience": resume_parsed.get("years_of_experience"),
        "skills": resume_parsed.get("skills", []),
        "summary": resume_parsed.get("summary"),
        "experience": [
            {
                "title": e.get("title"),
                "company": e.get("company"),
                "bullets": e.get("bullets", [])[:3],
            }
            for e in resume_parsed.get("experience", [])[:4]
        ],
        "education": resume_parsed.get("education", []),
        "certifications": resume_parsed.get("certifications", []),
    }, indent=2)

    user_prompt = (
        f"Job Title: {job.title}\n"
        f"Company: {job.company}\n"
        f"Location: {job.location}\n\n"
        f"Job Description:\n{job.description[:3000]}\n\n"
        f"Candidate Resume:\n{resume_summary}"
    )

    try:
        result = ai_client.complete_json(system=QUALIFY_SYSTEM, user=user_prompt)
        score = float(result.get("score", 0.0))
        return score, json.dumps(result)
    except Exception as e:
        log.error(f"Qualification failed for job {job.id}: {e}")
        return 0.0, json.dumps({"score": 0.0, "reasoning": str(e), "matching_skills": [], "missing_skills": []})


def batch_qualify_jobs(
    resume_parsed: dict,
    jobs: list[JobListing],
    ai_client: AIClient,
    threshold: float = 0.70,
    delay_between: float = 1.5,
) -> list[tuple[JobListing, float, str]]:
    """
    Qualify all jobs in sequence (respects API rate limits).
    Returns list of (job, score, notes_json) sorted by score descending.
    """
    results = []
    for i, job in enumerate(jobs):
        log.info(f"Qualifying job {i+1}/{len(jobs)}: {job.title} at {job.company}")
        score, notes = score_job_qualification(resume_parsed, job, ai_client)
        results.append((job, score, notes))
        if i < len(jobs) - 1:
            human_delay_sync(delay_between, delay_between + 1.0)

    results.sort(key=lambda x: x[1], reverse=True)
    return results
