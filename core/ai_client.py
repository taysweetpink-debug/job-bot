import json
import os
from pathlib import Path

import anthropic
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent.parent / ".env")


class AIClient:
    def __init__(self, model: str = "claude-sonnet-4-6"):
        api_key = os.getenv("ANTHROPIC_API_KEY")
        if not api_key:
            raise ValueError(
                "ANTHROPIC_API_KEY not set. Copy .env.example to .env and add your key."
            )
        self.client = anthropic.Anthropic(api_key=api_key)
        self.model = model

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=2, min=4, max=30),
        retry=retry_if_exception_type(anthropic.RateLimitError),
    )
    def complete(self, system: str, user: str, max_tokens: int = 4096) -> str:
        """Single-turn completion. Retries on rate limit."""
        message = self.client.messages.create(
            model=self.model,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        return message.content[0].text

    def complete_json(self, system: str, user: str, max_tokens: int = 2048) -> dict:
        """
        Call Claude and parse the response as JSON.
        Appends a JSON instruction to the system prompt automatically.
        """
        json_system = system + "\n\nIMPORTANT: Respond with valid JSON only. No markdown, no explanation, just the JSON object."
        raw = self.complete(json_system, user, max_tokens=max_tokens)
        # Strip markdown code fences if present
        raw = raw.strip()
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
            raw = raw.strip()
        return json.loads(raw)
