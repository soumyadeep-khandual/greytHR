"""
greytHR attendance automation - CLI entry point.

Usage:
    python -m src.main sign_in       # clock in
    python -m src.main sign_out      # clock out
    python -m src.main check         # check if today is a skip day
    python -m src.main sync_holidays # scrape & cache holidays
"""

import argparse
import logging
import random
import sys
import time
from datetime import date
from pathlib import Path

from src.config import SIGN_IN_JITTER_MINUTES, SIGN_OUT_JITTER_MINUTES, LOG_DIR
from src.greythr import GreytHRClient
from src.calendar_sync import should_skip_today, update_holidays_cache
from src.notifier import send_discord, send_discord_log_file

# ── logging ──────────────────────────────────────────────────────

LOG_DIR_PATH = Path(LOG_DIR)
LOG_DIR_PATH.mkdir(parents=True, exist_ok=True)
log_file = LOG_DIR_PATH / f"{date.today():%Y-%m-%d}.log"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.FileHandler(log_file, encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ],
)
logger = logging.getLogger("greythr-automation")


# ── core attendance flows ────────────────────────────────────────

def _apply_jitter(jitter_minutes: int, skip_delay: bool):
    """Sleep for a random duration up to jitter_minutes. No-op if skip_delay."""
    if skip_delay:
        return
    delay = random.randint(0, jitter_minutes * 60)
    logger.info("Jitter delay: %ds (%.1f min)", delay, delay / 60)
    time.sleep(delay)


def _run_sign_in(skip_delay: bool):
    """Sign-in: check state -> holidays/leaves -> jitter -> click."""
    logger.info("=== Sign In flow ===")

    with GreytHRClient() as client:
        client.login()

        if not client.is_signed_out():
            logger.info("Already signed in - skipping")
            send_discord("sign_in", False, reason="skipped: already signed in")
            return

        holidays = client.get_holidays()
        leaves = client.get_approved_leaves()
        if holidays:
            update_holidays_cache(holidays)

        skip, reason = should_skip_today(holidays, leaves)
        if skip:
            logger.info("Skipping sign-in: %s", reason)
            send_discord("sign_in", False, reason=f"skipped: {reason}")
            return

        _apply_jitter(SIGN_IN_JITTER_MINUTES, skip_delay)
        client.page.goto(client.page.url, wait_until="networkidle")

        if client.sign_in():
            logger.info("Sign-in successful")
            send_discord("sign_in", True)
        else:
            logger.error("Sign-in FAILED")
            send_discord("sign_in", False, reason="button not found")


def _run_sign_out(skip_delay: bool):
    """Sign-out: check state -> jitter -> click. No holiday/leave checks."""
    logger.info("=== Sign Out flow ===")

    with GreytHRClient() as client:
        client.login()

        if not client.is_signed_in():
            logger.info("Not signed in - skipping sign-out")
            send_discord("sign_out", False, reason="skipped: not signed in")
            return

        _apply_jitter(SIGN_OUT_JITTER_MINUTES, skip_delay)
        client.page.goto(client.page.url, wait_until="networkidle")

        if client.sign_out():
            logger.info("Sign-out successful")
            send_discord("sign_out", True)
        else:
            logger.error("Sign-out FAILED")
            send_discord("sign_out", False, reason="button not found")


# ── utility commands ─────────────────────────────────────────────

def cmd_check():
    """Check whether today should be skipped (offline + live scrape)."""
    logger.info("=== Calendar Check ===")

    skip, reason = should_skip_today()
    print(f"Skip today: {skip} - {reason}")

    try:
        with GreytHRClient() as client:
            client.login()
            holidays = client.get_holidays()
            leaves = client.get_approved_leaves()
            if holidays:
                update_holidays_cache(holidays)
            skip, reason = should_skip_today(holidays, leaves)
            print(f"After live scrape -> Skip today: {skip} - {reason}")
    except Exception as e:
        logger.warning("Live scrape failed, using fallback: %s", e)


def cmd_sync_holidays():
    """Scrape holidays + leaves and update the local cache."""
    logger.info("=== Sync Holidays ===")
    with GreytHRClient() as client:
        client.login()
        holidays = client.get_holidays()
        leaves = client.get_approved_leaves()
        if holidays:
            update_holidays_cache(holidays)
            msg = f"Synced {len(holidays)} holidays, {len(leaves)} leave dates"
            print(msg)
            send_discord("sync_holidays", True, details=msg)
        else:
            print("No holidays scraped - check logs")
            send_discord("sync_holidays", False, reason="no holidays found")


# ── CLI ──────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="greytHR Attendance Automation")
    parser.add_argument("action", choices=["sign_in", "sign_out", "check", "sync_holidays"])
    parser.add_argument("--no-delay", action="store_true", help="Skip random jitter")
    args = parser.parse_args()

    commands = {
        "sign_in": lambda: _run_sign_in(args.no_delay),
        "sign_out": lambda: _run_sign_out(args.no_delay),
        "check": cmd_check,
        "sync_holidays": cmd_sync_holidays,
    }

    exit_code = 0
    try:
        commands[args.action]()
    except Exception as e:
        logger.exception("Fatal error during %s: %s", args.action, e)
        send_discord(args.action, False, reason=f"Fatal: {e}")
        exit_code = 1
    finally:
        send_discord_log_file(log_file, action=args.action)

    sys.exit(exit_code)


if __name__ == "__main__":
    main()
