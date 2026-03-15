"""
Calendar sync module — determines whether today should be skipped.
Checks: weekends, company holidays (from greytHR or fallback JSON), approved leaves.
"""

import json
import logging
from datetime import date, datetime
from pathlib import Path

from src.config import HOLIDAYS_FILE

logger = logging.getLogger(__name__)


def load_fallback_holidays() -> set[str]:
    """Load the static holiday list from config/holidays.json."""
    path = Path(HOLIDAYS_FILE)
    if not path.exists():
        logger.warning("Fallback holidays file not found at %s", path)
        return set()
    try:
        data = json.loads(path.read_text())
        holidays = set(data.get("holidays", []))
        logger.info("Loaded %d fallback holidays", len(holidays))
        return holidays
    except Exception as e:
        logger.error("Error reading fallback holidays: %s", e)
        return set()


def should_skip_today(
    scraped_holidays: list[str] | None = None,
    scraped_leaves: list[str] | None = None,
    today: date | None = None,
) -> tuple[bool, str]:
    """
    Decide whether to skip attendance automation for today.

    Returns:
        (should_skip: bool, reason: str)
    """
    today = today or date.today()
    today_str = today.strftime("%Y-%m-%d")
    day_name = today.strftime("%A")

    # 1. Weekend check
    if today.weekday() in (5, 6):  # Saturday=5, Sunday=6
        reason = f"Today is {day_name} (weekend)"
        logger.info("SKIP: %s", reason)
        return True, reason

    # 2. Holiday check — prefer scraped, fall back to JSON
    holidays = set(scraped_holidays or [])
    if not holidays:
        holidays = load_fallback_holidays()

    if today_str in holidays:
        reason = f"Today ({today_str}) is a company holiday"
        logger.info("SKIP: %s", reason)
        return True, reason

    # 3. Approved leave check
    leaves = set(scraped_leaves or [])
    if today_str in leaves:
        reason = f"Today ({today_str}) is an approved leave day"
        logger.info("SKIP: %s", reason)
        return True, reason

    logger.info("Today (%s, %s) is a working day", today_str, day_name)
    return False, "Working day"


def update_holidays_cache(holidays: list[str]):
    """
    Persist scraped holidays to the fallback JSON so they survive
    across runs even if scraping fails next time.
    """
    path = Path(HOLIDAYS_FILE)
    try:
        data = {"description": "Auto-updated holiday list from greytHR", "holidays": sorted(set(holidays))}
        path.write_text(json.dumps(data, indent=2))
        logger.info("Updated holidays cache with %d dates", len(holidays))
    except Exception as e:
        logger.error("Failed to update holidays cache: %s", e)
