import asyncio
import random
import time


async def human_delay(min_s: float = 2.0, max_s: float = 5.0):
    """Random async sleep simulating human reaction time."""
    await asyncio.sleep(random.uniform(min_s, max_s))


def human_delay_sync(min_s: float = 2.0, max_s: float = 5.0):
    """Synchronous version for non-async contexts."""
    time.sleep(random.uniform(min_s, max_s))


async def typing_delay(locator, text: str, min_ms: int = 40, max_ms: int = 120):
    """Type text character-by-character with random delays to mimic human typing."""
    await locator.click()
    for char in text:
        await locator.type(char, delay=random.randint(min_ms, max_ms))


async def scroll_delay():
    """Short delay between scroll actions."""
    await asyncio.sleep(random.uniform(0.5, 1.5))
