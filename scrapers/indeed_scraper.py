import asyncio
import re
import urllib.parse
from datetime import datetime

from database.models import JobListing
from scrapers.base_scraper import BaseScraper
from utils.rate_limiter import human_delay


class IndeedScraper(BaseScraper):
    SOURCE = "indeed"
    BASE_URL = "https://www.indeed.com"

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
            self.log.info(f"Searching Indeed: '{title}' in '{location}'")
            found = await self._search_title(title, location, salary_min, max_jobs - len(jobs), require_quick)
            jobs.extend(found)
            await human_delay(3.0, 6.0)

        self.log.info(f"Indeed: found {len(jobs)} jobs total")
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
            "q": title,
            "l": location,
            "sort": "date",
            "fromage": "14",  # jobs posted in last 14 days
        }
        if salary_min:
            params["salary"] = str(salary_min)

        search_url = f"{self.BASE_URL}/jobs?" + urllib.parse.urlencode(params)
        await self.page.goto(search_url, wait_until="domcontentloaded", timeout=30000)
        await human_delay(2.0, 4.0)

        jobs = []
        page_num = 0

        while len(jobs) < limit:
            page_num += 1
            self.log.info(f"Indeed page {page_num} for '{title}'")
            page_jobs = await self._extract_jobs_from_page(title, require_quick)
            jobs.extend(page_jobs)

            if len(page_jobs) == 0:
                break

            # Try to go to next page
            next_btn = self.page.locator("a[data-testid='pagination-page-next']")
            if await next_btn.count() == 0:
                break

            await next_btn.click()
            await human_delay(2.5, 5.0)

            if len(jobs) >= limit:
                break

        return jobs[:limit]

    async def _extract_jobs_from_page(self, search_title: str, require_quick: bool) -> list[JobListing]:
        await self._scroll_to_bottom(max_scrolls=4)
        jobs = []

        job_cards = self.page.locator("div.job_seen_beacon, div[data-testid='jobcard-container']")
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
        # Extract job ID from data attribute or link
        job_link = card.locator("a[data-jk], a[id^='job_']").first
        if await job_link.count() == 0:
            job_link = card.locator("h2 a").first

        href = await self._safe_attr(job_link, "href")
        job_id = await self._safe_attr(job_link, "data-jk")

        if not job_id:
            # Try to extract from href
            match = re.search(r"jk=([a-zA-Z0-9]+)", href)
            job_id = match.group(1) if match else None

        if not job_id:
            return None

        if self._is_known_job(self.SOURCE, job_id):
            return None

        title = await self._safe_text(card.locator("h2.jobTitle span, h2[class*='jobTitle'] span[title]"))
        if not title:
            title = await self._safe_text(card.locator("h2 a span"))

        company = await self._safe_text(card.locator("[data-testid='company-name'], .companyName"))
        location = await self._safe_text(card.locator("[data-testid='text-location'], .companyLocation"))
        salary = await self._safe_text(card.locator(".salary-snippet-container, [data-testid='attribute_snippet_testid']"))

        if not title or not company:
            return None

        # Check for Indeed Easy Apply indicator
        easy_apply_el = card.locator("span:has-text('Easily apply'), .iaLabel, [aria-label*='Easily apply']")
        is_quick_apply = await easy_apply_el.count() > 0

        if require_quick and not is_quick_apply:
            return None

        # Build apply URL
        if href and not href.startswith("http"):
            apply_url = self.BASE_URL + href
        elif href:
            apply_url = href
        else:
            apply_url = f"{self.BASE_URL}/viewjob?jk={job_id}"

        # Get full description by clicking the card
        description = await self._get_job_description(card, apply_url)

        return JobListing(
            id=0,
            source=self.SOURCE,
            external_id=job_id,
            title=title,
            company=company,
            location=location,
            salary_range=salary or None,
            description=description,
            quick_apply=is_quick_apply,
            apply_url=apply_url,
            scraped_at=datetime.now(),
        )

    async def _get_job_description(self, card, apply_url: str) -> str:
        """Click job card to load description in the side panel."""
        try:
            await card.click()
            await human_delay(1.5, 3.0)
            # Indeed loads description in a right-side panel
            desc_el = self.page.locator(
                "#jobDescriptionText, div[id*='jobDescription'], .jobsearch-jobDescriptionText"
            )
            if await desc_el.count() > 0:
                return (await desc_el.first.inner_text()).strip()
        except Exception as e:
            self.log.debug(f"Could not get description via panel: {e}")
        return ""
