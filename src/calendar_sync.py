"""
Calendar sync - determines whether today should be skipped.
Checks: weekends, company holidays (scraped or cached JSON), approved leaves.
"""

import json
import logging
from datetime import date
from pathlib import Path

from src.config import HOLIDAYS_FILE

logger = logging.getLogger(__name__)


def load_fallback_holidays() -> set[str]:
    """Load holiday dates from the cached config/holidays.json."""
    path = Path(HOLIDAYS_FILE)
    if not path.exists():
        logger.warning("No holidays cache at %s", path)
        return set()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        holidays = set(data.get("holidays", []))
        logger.info("Loaded %d cached holidays", len(holidays))
        return holidays
    except Exception as e:
        logger.error("Error reading holidays cache: %s", e)
        return set()


def should_skip_today(
    scraped_holidays: list[str] | None = None,
    scraped_leaves: list[str] | None = None,
    today: date | None = None,
) -> tuple[bool, str]:
    """Decide whether to skip attendance today. Returns (should_skip, reason)."""
    today = today or date.today()
    today_str = today.strftime("%Y-%m-%d")
    day_name = today.strftime("%A")

    if today.weekday() in (5, 6):
        reason = f"{day_name} (weekend)"
        logger.info("SKIP: %s", reason)
        return True, reason

    holidays = set(scraped_holidays or []) or load_fallback_holidays()
    if today_str in holidays:
        reason = f"{today_str} is a company holiday"
        logger.info("SKIP: %s", reason)
        return True, reason

    if today_str in set(scraped_leaves or []):
        reason = f"{today_str} is an approved leave"
        logger.info("SKIP: %s", reason)
        return True, reason

    logger.info("Today (%s, %s) is a working day", today_str, day_name)
    return False, "Working day"


def update_holidays_cache(holidays: list[str]):
    """Persist scraped holidays to JSON for offline fallback."""
    path = Path(HOLIDAYS_FILE)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        data = {
            "description": "Auto-updated from greytHR",
            "holidays": sorted(set(holidays)),
        }
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        logger.info("Updated holidays cache with %d dates", len(holidays))
    except Exception as e:
        logger.error("Failed to update holidays cache: %s", e)
