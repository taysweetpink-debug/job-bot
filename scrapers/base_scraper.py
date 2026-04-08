import random
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Optional

from database.models import JobListing
from utils.logger import get_logger
from utils.rate_limiter import human_delay, scroll_delay

BROWSER_PROFILE_DIR = Path(__file__).parent.parent / "data" / "browser_profile"


class BaseScraper(ABC):
    def __init__(self, page, db_manager=None):
        self.page = page
        self.db = db_manager
        self.log = get_logger(self.__class__.__name__)

    @abstractmethod
    async def search_jobs(self, config: dict) -> list[JobListing]:
        """Search for jobs using the given config. Returns list of JobListing objects."""

    async def _delay(self, min_s: float = 2.0, max_s: float = 5.0):
        await human_delay(min_s, max_s)

    async def _scroll_to_bottom(self, max_scrolls: int = 8):
        """Scroll down the page to load lazy-loaded content."""
        for _ in range(max_scrolls):
            await self.page.keyboard.press("End")
            await scroll_delay()

    async def _safe_text(self, locator, default: str = "") -> str:
        """Extract text from a locator, returning default if not found."""
        try:
            el = locator
            if await el.count() > 0:
                return (await el.first.inner_text()).strip()
        except Exception:
            pass
        return default

    async def _safe_attr(self, locator, attr: str, default: str = "") -> str:
        """Extract attribute from a locator, returning default if not found."""
        try:
            if await locator.count() > 0:
                val = await locator.first.get_attribute(attr)
                return val or default
        except Exception:
            pass
        return default

    def _is_known_job(self, source: str, external_id: str) -> bool:
        """Check if job already exists in DB."""
        if self.db is None:
            return False
        try:
            with self.db._conn() as conn:
                row = conn.execute(
                    "SELECT id FROM job_listings WHERE source=? AND external_id=?",
                    (source, external_id),
                ).fetchone()
                return row is not None
        except Exception:
            return False


async def create_browser_context(playwright, headless: bool = False):
    """
    Create a persistent browser context that saves cookies/session between runs.
    On first run for a site, the user needs to log in manually.
    """
    BROWSER_PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    context = await playwright.chromium.launch_persistent_context(
        user_data_dir=str(BROWSER_PROFILE_DIR),
        headless=headless,
        viewport={"width": 1920, "height": 1080},
        args=[
            "--disable-blink-features=AutomationControlled",
            "--no-sandbox",
            "--disable-dev-shm-usage",
        ],
        ignore_default_args=["--enable-automation"],
        user_agent=(
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0.0.0 Safari/537.36"
        ),
    )
    return context
