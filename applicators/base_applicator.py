import json
from abc import ABC, abstractmethod
from pathlib import Path

from core.ai_client import AIClient
from database.db_manager import DBManager
from database.models import Application, ApplicationStatus, JobListing, Resume
from utils.logger import get_logger
from utils.rate_limiter import human_delay, typing_delay

SCREENING_SYSTEM = """You are helping fill out a job application form. Given a resume and an application question with possible answer options, choose the best answer.

Rules:
- For yes/no work authorization questions: if work_authorized=true, answer "Yes"
- For sponsorship questions: if require_sponsorship=false, answer "No"
- For salary questions: use the salary_min from config, or leave as provided
- For experience questions: compute from the resume's years_of_experience or specific skill mentions
- Return ONLY the exact text of the best answer option. Nothing else."""


class BaseApplicator(ABC):
    def __init__(self, page, ai_client: AIClient, db: DBManager, app_config: dict):
        self.page = page
        self.ai = ai_client
        self.db = db
        self.config = app_config
        self.log = get_logger(self.__class__.__name__)

    @abstractmethod
    async def apply(
        self,
        application: Application,
        job: JobListing,
        resume: Resume,
    ) -> ApplicationStatus:
        """
        Execute the full application flow.
        Returns the final ApplicationStatus.
        """

    async def _answer_screening_question(
        self,
        question_text: str,
        options: list[str],
        resume_parsed: dict,
    ) -> str:
        """Use Claude to pick the best answer from a list of options."""
        # Rule-based shortcuts first
        q_lower = question_text.lower()
        if "authorized" in q_lower or "legally" in q_lower:
            return "Yes" if self.config.get("work_authorized", True) else "No"
        if "sponsor" in q_lower:
            return "No" if not self.config.get("require_sponsorship", False) else "Yes"

        # Fall back to Claude
        opts_str = "\n".join(f"- {o}" for o in options)
        prompt = (
            f"Question: {question_text}\n"
            f"Options:\n{opts_str}\n\n"
            f"Resume summary: {json.dumps({'skills': resume_parsed.get('skills', []), 'years': resume_parsed.get('years_of_experience')})}"
        )
        answer = self.ai.complete(system=SCREENING_SYSTEM, user=prompt, max_tokens=50)
        return answer.strip()

    async def _fill_text_field(self, locator, text: str):
        """Clear and fill a text input with human-like typing."""
        await locator.click()
        await locator.fill("")
        await typing_delay(locator, text)

    async def _wait_for_confirmation(self, success_texts: list[str], timeout_ms: int = 10000) -> bool:
        """Wait for any of the success text strings to appear on the page."""
        for text in success_texts:
            try:
                await self.page.wait_for_selector(
                    f"text={text}", timeout=timeout_ms // len(success_texts)
                )
                return True
            except Exception:
                pass
        return False

    async def _screenshot(self, name: str):
        """Save a screenshot for debugging."""
        screenshots_dir = Path("data/screenshots")
        screenshots_dir.mkdir(parents=True, exist_ok=True)
        path = screenshots_dir / f"{name}.png"
        await self.page.screenshot(path=str(path))
        self.log.info(f"Screenshot saved: {path}")
