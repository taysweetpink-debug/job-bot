import re
import urllib.parse
from datetime import datetime

from database.models import JobListing
from scrapers.base_scraper import BaseScraper
from utils.rate_limiter import human_delay


class ZipRecruiterScraper(BaseScraper):
    SOURCE = "ziprecruiter"
    BASE_URL = "https://www.ziprecruiter.com"

    async def search_jobs(self, config: dict) -> list[JobListing]:
        jobs = []
        titles = config.get("job_titles", [])
        location = config.get("location", "Remote")
        max_jobs = config.get("max_jobs_per_run", 30)
        require_quick = config.get("require_quick_apply", True)
        salary_min = config.get("salary_min")

        for title in titles:
            if len(jobs) >= max_jobs:
                break
            self.log.info(f"Searching ZipRecruiter: '{title}' in '{location}'")
            found = await self._search_title(title, location, salary_min, max_jobs - len(jobs), require_quick)
            jobs.extend(found)
            await human_delay(3.0, 6.0)

        self.log.info(f"ZipRecruiter: found {len(jobs)} jobs total")
        return jobs

    async def _search_title(
        self,
        title: str,
        location: str,
        salary_min: int,
        limit: int,
        require_quick: bool,
    ) -> list[JobListing]:
        params = {
            "search": title,
            "location": location,
            "days": "14",
        }
        if salary_min:
            params["salary_min"] = str(salary_min)

        search_url = f"{self.BASE_URL}/jobs/search?" + urllib.parse.urlencode(params)
        await self.page.goto(search_url, wait_until="domcontentloaded", timeout=30000)
        await human_delay(2.0, 4.0)

        jobs = []
        page_num = 0

        while len(jobs) < limit:
            page_num += 1
            self.log.info(f"ZipRecruiter page {page_num} for '{title}'")
            page_jobs = await self._extract_jobs_from_page(require_quick)
            jobs.extend(page_jobs)

            if len(page_jobs) == 0:
                break

            # Next page
            next_btn = self.page.locator("a[title='Next Page'], a[aria-label='Next Page']")
            if await next_btn.count() == 0:
                break

            await next_btn.first.click()
            await human_delay(2.5, 5.0)

            if len(jobs) >= limit:
                break

        return jobs[:limit]

    async def _extract_jobs_from_page(self, require_quick: bool) -> list[JobListing]:
        await self._scroll_to_bottom(max_scrolls=4)
        jobs = []

        job_cards = self.page.locator(
            "article[class*='job_result'], div[class*='jobList'] article, li[class*='job-listing']"
        )
        count = await job_cards.count()
        self.log.info(f"  Found {count} job cards on page")

        for i in range(count):
            try:
                card = job_cards.nth(i)
                job = await self._parse_job_card(card, require_quick)
                if job:
                    jobs.append(job)
            except Exception as e:
                self.log.debug(f"  Failed to parse card {i}: {e}")

        return jobs

    async def _parse_job_card(self, card, require_quick: bool) -> JobListing | None:
        # Extract job ID from data attribute
        job_id = await self._safe_attr(card, "data-job_id")
        if not job_id:
            job_id = await self._safe_attr(card, "data-id")

        # Try link href as fallback ID source
        job_link = card.locator("a[href*='/jobs/'], a[class*='job_link']").first
        href = await self._safe_attr(job_link, "href")

        if not job_id and href:
            match = re.search(r"/jobs/([^/?]+)", href)
            if match:
                job_id = match.group(1)

        if not job_id:
            return None

        if self._is_known_job(self.SOURCE, job_id):
            return None

        title = await self._safe_text(card.locator("h2[class*='title'], a[class*='job_link'] h2, .job_title"))
        if not title:
            title = await self._safe_text(card.locator("h2").first)

        company = await self._safe_text(card.locator("[class*='company'], a[class*='company_name']"))
        location = await self._safe_text(card.locator("[class*='location'], p[class*='location']"))
        salary = await self._safe_text(card.locator("[class*='salary'], [data-salary]"))

        if not title or not company:
            return None

        # ZipRecruiter shows "1-Click Apply" badge for quick apply jobs
        quick_el = card.locator(
            "span:has-text('1-Click Apply'), [class*='one_click'], [data-one_click_apply]"
        )
        is_quick_apply = await quick_el.count() > 0

        if require_quick and not is_quick_apply:
            return None

        if href and not href.startswith("http"):
            apply_url = self.BASE_URL + href
        elif href:
            apply_url = href
        else:
            apply_url = f"{self.BASE_URL}/jobs/{job_id}"

        description = await self._get_job_description(card)

        return JobListing(
            id=0,
            source=self.SOURCE,
            external_id=job_id,
            title=title,
            company=company,
            location=location or "Not specified",
            salary_range=salary or None,
            description=description,
            quick_apply=is_quick_apply,
            apply_url=apply_url,
            scraped_at=datetime.now(),
        )

    async def _get_job_description(self, card) -> str:
        """Expand job card to get full description."""
        try:
            await card.click()
            await human_delay(1.5, 3.0)
            desc_el = self.page.locator(
                "[class*='job_description'], [class*='jobDescription'], .jobDescriptionSection"
            )
            if await desc_el.count() > 0:
                return (await desc_el.first.inner_text()).strip()
        except Exception as e:
            self.log.debug(f"Could not get description: {e}")
        return ""
