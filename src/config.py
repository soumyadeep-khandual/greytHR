"""
Configuration - reads from .env locally, from GitHub Secrets in CI.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

_ROOT = Path(__file__).resolve().parent.parent

# ── greytHR portal ────────────────────────────────────────────────
GREYTHR_URL = os.getenv("GREYTHR_URL", "https://yourcompany.greythr.com")
GREYTHR_EMPLOYEE_ID = os.getenv("GREYTHR_EMPLOYEE_ID", "")
GREYTHR_PASSWORD = os.getenv("GREYTHR_PASSWORD", "")

# ── Discord ───────────────────────────────────────────────────────
DISCORD_WEBHOOK_URL = os.getenv("DISCORD_WEBHOOK_URL", "")

# ── Jitter (random delay in minutes before clicking) ─────────────
SIGN_IN_JITTER_MINUTES = int(os.getenv("SIGN_IN_JITTER_MINUTES", "5"))
SIGN_OUT_JITTER_MINUTES = int(os.getenv("SIGN_OUT_JITTER_MINUTES", "5"))

# ── Paths ─────────────────────────────────────────────────────────
LOG_DIR = str(_ROOT / "logs")
HOLIDAYS_FILE = str(_ROOT / "config" / "holidays.json")

# ── Browser ───────────────────────────────────────────────────────
HEADLESS = os.getenv("HEADLESS", "true").lower() == "true"
SLOW_MO = int(os.getenv("SLOW_MO", "300"))
TIMEOUT = int(os.getenv("TIMEOUT", "30000"))
