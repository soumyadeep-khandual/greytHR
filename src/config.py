"""
Configuration — reads from .env locally, from GitHub Secrets in CI.
"""

import os
from dotenv import load_dotenv

load_dotenv()

# ── greytHR portal ────────────────────────────────────────────────
GREYTHR_URL = os.getenv("GREYTHR_URL", "https://yourcompany.greythr.com")
GREYTHR_EMPLOYEE_ID = os.getenv("GREYTHR_EMPLOYEE_ID", "")
GREYTHR_PASSWORD = os.getenv("GREYTHR_PASSWORD", "")

# ── Discord ───────────────────────────────────────────────────────
DISCORD_WEBHOOK_URL = os.getenv("DISCORD_WEBHOOK_URL", "")

# ── Jitter (random delay in minutes before clicking) ─────────────
SIGN_IN_JITTER_MINUTES = int(os.getenv("SIGN_IN_JITTER_MINUTES", "15"))
SIGN_OUT_JITTER_MINUTES = int(os.getenv("SIGN_OUT_JITTER_MINUTES", "15"))

# ── Paths ─────────────────────────────────────────────────────────
LOG_DIR = os.path.join(os.path.dirname(__file__), "..", "logs")
HOLIDAYS_FILE = os.path.join(os.path.dirname(__file__), "..", "config", "holidays.json")

# ── Browser ───────────────────────────────────────────────────────
HEADLESS = os.getenv("HEADLESS", "true").lower() == "true"
SLOW_MO = int(os.getenv("SLOW_MO", "100"))
TIMEOUT = int(os.getenv("TIMEOUT", "30000"))
