import json

from applicators.base_applicator import BaseApplicator
from database.models import Application, ApplicationStatus, JobListing, Resume
from utils.rate_limiter import human_delay, typing_delay


class IndeedApplicator(BaseApplicator):

    async def apply(
        self,
        application: Application,
        job: JobListing,
        resume: Resume,
    ) -> ApplicationStatus:
        self.log.info(f"Applying to: {job.title} at {job.company} (Indeed)")
        resume_parsed = json.loads(resume.parsed_json)

        try:
            self.db.update_status(application.id, ApplicationStatus.APPLYING)
            await self.page.goto(job.apply_url, wait_until="domcontentloaded", timeout=30000)
            await human_delay(2.0, 4.0)

            # Click "Apply now" or "Easily apply" button
            apply_btn = self.page.locator(
                "button:has-text('Apply now'), "
                "button:has-text('Easily apply'), "
                "a:has-text('Apply now'), "
                "[aria-label*='Apply']"
            ).first
            if await apply_btn.count() == 0:
                self.log.warning(f"No apply button found for job {job.id}")
                return ApplicationStatus.MANUAL

            await apply_btn.click()
            await human_delay(2.0, 3.5)

            # Handle the multi-step application modal
            status = await self._handle_application_flow(application, job, resume, resume_parsed)
            return status

        except Exception as e:
            self.log.error(f"Application failed for job {job.id}: {e}")
            await self._screenshot(f"indeed_error_{job.id}")
            return ApplicationStatus.FAILED

    async def _handle_application_flow(
        self, application: Application, job: JobListing, resume: Resume, resume_parsed: dict
    ) -> ApplicationStatus:
        """Walk through the Indeed Easy Apply multi-step modal."""
        max_steps = 8

        for step_num in range(max_steps):
            self.log.info(f"  Indeed apply step {step_num + 1}")

            # Check for success
            if await self._wait_for_confirmation(
                ["Application submitted", "application was sent", "Your application was received"],
                timeout_ms=2000,
            ):
                self.log.info(f"  Application submitted successfully!")
                return ApplicationStatus.APPLIED

            # Check if redirected away from Indeed (external application)
            if "indeed.com" not in self.page.url and "smartapply" not in self.page.url:
                self.log.warning(f"  Redirected to external site: {self.page.url}")
                return ApplicationStatus.MANUAL

            step_type = await self._detect_step_type()
            self.log.info(f"  Step type: {step_type}")

            if step_type == "resume":
                await self._handle_resume_step(resume.file_path)
            elif step_type == "cover_letter":
                await self._handle_cover_letter_step(application.cover_letter_text or "")
            elif step_type == "contact":
                await self._handle_contact_step(resume_parsed)
            elif step_type == "screening":
                await self._handle_screening_step(resume_parsed)
            elif step_type == "review":
                await self._click_submit()
                await human_delay(2.0, 4.0)
                continue
            else:
                # Unknown step — try clicking Next
                self.log.warning(f"  Unknown step, attempting to advance")
                if not await self._click_next():
                    return ApplicationStatus.MANUAL

            await human_delay(1.5, 3.0)
            await self._click_next()
            await human_delay(1.5, 2.5)

        return ApplicationStatus.MANUAL

    async def _detect_step_type(self) -> str:
        """Inspect the current modal/page to classify the step."""
        # Resume upload
        if await self.page.locator("input[type='file']").count() > 0:
            return "resume"

        # Cover letter textarea
        cover_labels = self.page.locator("label:has-text('Cover letter'), textarea[aria-label*='cover']")
        if await cover_labels.count() > 0:
            return "cover_letter"

        # Review/submit page
        review_heading = self.page.locator("h1:has-text('Review'), h2:has-text('Review your application')")
        if await review_heading.count() > 0:
            return "review"

        # Contact info page
        contact_fields = self.page.locator("input[name='name'], input[aria-label*='phone'], input[type='tel']")
        if await contact_fields.count() > 0:
            return "contact"

        # Screening questions (dropdowns, radio buttons, etc.)
        screening = self.page.locator("select, input[type='radio'], fieldset")
        if await screening.count() > 0:
            return "screening"

        return "unknown"

    async def _handle_resume_step(self, resume_path: str):
        """Upload resume file."""
        file_input = self.page.locator("input[type='file']").first
        await file_input.set_input_files(resume_path)
        self.log.info(f"  Uploaded resume: {resume_path}")
        await human_delay(1.0, 2.0)

    async def _handle_cover_letter_step(self, cover_letter_text: str):
        """Paste cover letter into textarea."""
        textarea = self.page.locator(
            "textarea[aria-label*='cover'], textarea[name*='cover'], "
            "div[aria-label*='cover letter'] textarea"
        ).first
        if await textarea.count() > 0 and cover_letter_text:
            await textarea.fill(cover_letter_text)
            self.log.info("  Filled cover letter")

    async def _handle_contact_step(self, resume_parsed: dict):
        """Fill in contact information fields."""
        fields = {
            "input[name='name'], input[aria-label*='name']": resume_parsed.get("name", ""),
            "input[type='email'], input[name='email']": resume_parsed.get("email", ""),
            "input[type='tel'], input[name='phone']": resume_parsed.get("phone", ""),
        }
        for selector, value in fields.items():
            if not value:
                continue
            field = self.page.locator(selector).first
            if await field.count() > 0:
                existing = await field.input_value()
                if not existing:
                    await field.fill(value)

    async def _handle_screening_step(self, resume_parsed: dict):
        """Handle screening questions with rule-based + AI fallback."""
        # Handle dropdowns
        selects = self.page.locator("select")
        count = await selects.count()
        for i in range(count):
            sel = selects.nth(i)
            label_id = await sel.get_attribute("id") or ""
            # Get label text
            label_el = self.page.locator(f"label[for='{label_id}']")
            question = await self._safe_text(label_el)
            if not question:
                continue

            options_els = sel.locator("option")
            opts = []
            for j in range(await options_els.count()):
                text = await options_els.nth(j).inner_text()
                if text.strip() and text.strip() != "Select...":
                    opts.append(text.strip())

            if opts:
                answer = await self._answer_screening_question(question, opts, resume_parsed)
                try:
                    await sel.select_option(label=answer)
                except Exception:
                    await sel.select_option(index=1)

        # Handle radio button groups
        fieldsets = self.page.locator("fieldset")
        for i in range(await fieldsets.count()):
            fs = fieldsets.nth(i)
            legend = await self._safe_text(fs.locator("legend"))
            if not legend:
                continue
            radio_labels = fs.locator("label")
            opts = []
            for j in range(await radio_labels.count()):
                opts.append(await radio_labels.nth(j).inner_text())
            if opts:
                answer = await self._answer_screening_question(legend, opts, resume_parsed)
                try:
                    matching = fs.locator(f"label:has-text('{answer}')")
                    if await matching.count() > 0:
                        radio = fs.locator(f"input[type='radio']").nth(
                            [o.strip() for o in opts].index(answer)
                        )
                        await radio.check()
                except Exception:
                    pass

    async def _click_next(self) -> bool:
        """Click the Next/Continue button. Returns True if found."""
        next_btn = self.page.locator(
            "button:has-text('Next'), button:has-text('Continue'), "
            "button[aria-label='Next'], button[data-testid='next-button']"
        ).first
        if await next_btn.count() > 0:
            await next_btn.click()
            return True
        return False

    async def _click_submit(self):
        """Click the final submit button."""
        submit_btn = self.page.locator(
            "button:has-text('Submit'), button:has-text('Submit application'), "
            "button[aria-label='Submit application']"
        ).first
        if await submit_btn.count() > 0:
            await submit_btn.click()

    async def _safe_text(self, locator, default: str = "") -> str:
        try:
            if await locator.count() > 0:
                return (await locator.first.inner_text()).strip()
        except Exception:
            pass
        return default
