import shutil
from pathlib import Path
from datetime import datetime

UPLOADS_DIR = Path(__file__).parent.parent / "data" / "uploads"
COVER_LETTERS_DIR = Path(__file__).parent.parent / "data" / "cover_letters"


def save_uploaded_file(uploaded_file) -> Path:
    """
    Save a Streamlit UploadedFile to disk.
    Returns the path where it was saved.
    """
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_name = uploaded_file.name.replace(" ", "_")
    dest = UPLOADS_DIR / f"{timestamp}_{safe_name}"
    with open(dest, "wb") as f:
        f.write(uploaded_file.getbuffer())
    return dest


def save_cover_letter(text: str, company: str, title: str) -> Path:
    """Save generated cover letter text to disk. Returns file path."""
    COVER_LETTERS_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_company = "".join(c if c.isalnum() else "_" for c in company)[:30]
    safe_title = "".join(c if c.isalnum() else "_" for c in title)[:30]
    path = COVER_LETTERS_DIR / f"{timestamp}_{safe_company}_{safe_title}.txt"
    path.write_text(text, encoding="utf-8")
    return path
