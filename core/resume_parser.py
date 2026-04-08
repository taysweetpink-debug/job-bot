import json
from pathlib import Path

import pdfplumber
from docx import Document

from core.ai_client import AIClient
from utils.logger import get_logger

log = get_logger(__name__)

PARSE_SYSTEM = """You are an expert resume parser. Extract all information from the provided resume text and return it as a structured JSON object.

Return exactly this structure (omit fields that are not present in the resume):
{
  "name": "Full Name",
  "email": "email@example.com",
  "phone": "555-555-5555",
  "location": "City, State",
  "linkedin": "linkedin.com/in/...",
  "summary": "Brief professional summary",
  "years_of_experience": 5,
  "skills": ["Python", "SQL", "etc"],
  "experience": [
    {
      "title": "Job Title",
      "company": "Company Name",
      "location": "City, State",
      "start_date": "Jan 2020",
      "end_date": "Present",
      "bullets": ["Achievement 1", "Achievement 2"]
    }
  ],
  "education": [
    {
      "degree": "Bachelor of Science in Computer Science",
      "school": "University Name",
      "graduation_year": 2018
    }
  ],
  "certifications": ["AWS Certified Developer", "etc"],
  "languages": ["English", "Spanish"]
}"""


def extract_text_from_pdf(file_path: str) -> str:
    """Extract raw text from a PDF using pdfplumber."""
    text_parts = []
    with pdfplumber.open(file_path) as pdf:
        for page in pdf.pages:
            page_text = page.extract_text()
            if page_text:
                text_parts.append(page_text)
    return "\n".join(text_parts)


def extract_text_from_docx(file_path: str) -> str:
    """Extract raw text from a DOCX file."""
    doc = Document(file_path)
    parts = []
    for para in doc.paragraphs:
        if para.text.strip():
            parts.append(para.text)
    # Also extract tables
    for table in doc.tables:
        for row in table.rows:
            row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
            if row_text:
                parts.append(row_text)
    return "\n".join(parts)


def extract_text(file_path: str) -> str:
    """Auto-detect file type and extract text."""
    path = Path(file_path)
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return extract_text_from_pdf(file_path)
    elif suffix in (".docx", ".doc"):
        return extract_text_from_docx(file_path)
    else:
        raise ValueError(f"Unsupported file type: {suffix}. Use PDF or DOCX.")


def parse_resume_with_ai(raw_text: str, ai_client: AIClient) -> dict:
    """Send raw resume text to Claude and get structured JSON back."""
    log.info("Parsing resume with AI...")

    # Trim to 6000 chars to avoid hitting API limits — more than enough for any resume
    trimmed = raw_text[:6000]
    if len(raw_text) > 6000:
        log.info(f"Resume text trimmed from {len(raw_text)} to 6000 chars")

    result = ai_client.complete_json(
        system=PARSE_SYSTEM,
        user=f"Parse this resume:\n\n{trimmed}",
        max_tokens=3000,
    )
    log.info(f"Parsed resume for: {result.get('name', 'Unknown')}")
    return result


def process_resume(file_path: str, ai_client: AIClient) -> tuple[str, str]:
    """
    Full pipeline: extract text → parse with AI.
    Returns (raw_text, parsed_json_string).
    """
    raw_text = extract_text(file_path)
    parsed = parse_resume_with_ai(raw_text, ai_client)
    return raw_text, json.dumps(parsed)
