import json

from applicators.base_applicator import BaseApplicator
from database.models import Application, ApplicationStatus, JobListing, Resume
from utils.rate_limiter import human_delay


class ZipRecruiterApplicator(BaseApplicator):

    async def apply(
        self,
        application: Application,
        job: JobListing,
        resume: Resume,
    ) -> ApplicationStatus:
        self.log.info(f"Applying to: {job.title} at {job.company} (ZipRecruiter)")
        resume_parsed = json.loads(resume.parsed_json)

        try:
            self.db.update_status(application.id, ApplicationStatus.APPLYING)
            await self.page.goto(job.apply_url, wait_until="domcontentloaded", timeout=30000)
            await human_delay(2.0, 4.0)

            # ZipRecruiter 1-Click Apply button
            apply_btn = self.page.locator(
                "button:has-text('1-Click Apply'), "
                "button:has-text('Apply Now'), "
                "a:has-text('Apply Now'), "
                "[data-testid='apply-button']"
            ).first

            if await apply_btn.count() == 0:
                self.log.warning(f"No apply button found for job {job.id}")
                return ApplicationStatus.MANUAL

            await apply_btn.click()
            await human_delay(2.0, 3.5)

            return await self._handle_application_flow(application, job, resume, resume_parsed)

        except Exception as e:
            self.log.error(f"Application failed for job {job.id}: {e}")
            await self._screenshot(f"ziprecruiter_error_{job.id}")
            return ApplicationStatus.FAILED

    async def _handle_application_flow(
        self, application: Application, job: JobListing, resume: Resume, resume_parsed: dict
    ) -> ApplicationStatus:
        """Walk through ZipRecruiter's application modal."""
        max_steps = 8

        for step_num in range(max_steps):
            self.log.info(f"  ZipRecruiter apply step {step_num + 1}")

            # Check for success confirmation
            if await self._wait_for_confirmation(
                ["Application Submitted", "applied successfully", "You applied", "application was sent"],
                timeout_ms=2000,
            ):
                self.log.info("  Application submitted successfully!")
                return ApplicationStatus.APPLIED

            # Check for external redirect
            if "ziprecruiter.com" not in self.page.url:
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
                if not await self._click_next():
                    return ApplicationStatus.MANUAL

            await human_delay(1.5, 3.0)
            await self._click_next()
            await human_delay(1.5, 2.5)

        return ApplicationStatus.MANUAL

    async def _detect_step_type(self) -> str:
        if await self.page.locator("input[type='file']").count() > 0:
            return "resume"

        cover = self.page.locator("textarea[placeholder*='cover'], label:has-text('Cover Letter')")
        if await cover.count() > 0:
            return "cover_letter"

        review = self.page.locator("h2:has-text('Review'), h1:has-text('Review')")
        if await review.count() > 0:
            return "review"

        contact = self.page.locator("input[name='first_name'], input[name='email'], input[type='tel']")
        if await contact.count() > 0:
            return "contact"

        screening = self.page.locator("select, input[type='radio'], fieldset")
        if await screening.count() > 0:
            return "screening"

        return "unknown"

    async def _handle_resume_step(self, resume_path: str):
        file_input = self.page.locator("input[type='file']").first
        await file_input.set_input_files(resume_path)
        self.log.info(f"  Uploaded resume")
        await human_delay(1.0, 2.0)

    async def _handle_cover_letter_step(self, cover_letter_text: str):
        textarea = self.page.locator(
            "textarea[placeholder*='cover'], textarea[name*='cover'], textarea[aria-label*='cover']"
        ).first
        if await textarea.count() > 0 and cover_letter_text:
            await textarea.fill(cover_letter_text)
            self.log.info("  Filled cover letter")

    async def _handle_contact_step(self, resume_parsed: dict):
        name_parts = (resume_parsed.get("name") or "").split(" ", 1)
        first_name = name_parts[0] if name_parts else ""
        last_name = name_parts[1] if len(name_parts) > 1 else ""

        fields = {
            "input[name='first_name'], input[aria-label*='First name']": first_name,
            "input[name='last_name'], input[aria-label*='Last name']": last_name,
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
        selects = self.page.locator("select")
        for i in range(await selects.count()):
            sel = selects.nth(i)
            label_id = await sel.get_attribute("id") or ""
            label_el = self.page.locator(f"label[for='{label_id}']")
            question = ""
            try:
                if await label_el.count() > 0:
                    question = (await label_el.first.inner_text()).strip()
            except Exception:
                pass

            if not question:
                continue

            opts_els = sel.locator("option")
            opts = []
            for j in range(await opts_els.count()):
                text = await opts_els.nth(j).inner_text()
                if text.strip() and text.strip() not in ("Select", "Select...", "--"):
                    opts.append(text.strip())

            if opts:
                answer = await self._answer_screening_question(question, opts, resume_parsed)
                try:
                    await sel.select_option(label=answer)
                except Exception:
                    await sel.select_option(index=1)

    async def _click_next(self) -> bool:
        next_btn = self.page.locator(
            "button:has-text('Next'), button:has-text('Continue'), "
            "button[type='submit']:not(:has-text('Submit application'))"
        ).first
        if await next_btn.count() > 0:
            await next_btn.click()
            return True
        return False

    async def _click_submit(self):
        submit_btn = self.page.locator(
            "button:has-text('Submit'), button:has-text('Submit Application')"
        ).first
        if await submit_btn.count() > 0:
            await submit_btn.click()
