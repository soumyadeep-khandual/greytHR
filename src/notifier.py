"""
Discord webhook notifier for greytHR automation.
Sends rich embeds and log code blocks. Silently no-ops if webhook URL is unset.
"""

import json
import logging
import urllib.request
from datetime import datetime
from pathlib import Path

from src.config import DISCORD_WEBHOOK_URL

logger = logging.getLogger("greythr-automation")

ACTION_LABELS = {
    "sign_in": "Sign In",
    "sign_out": "Sign Out",
    "sync_holidays": "Holiday Sync",
    "check": "Calendar Check",
}

_HEADERS = {"Content-Type": "application/json", "User-Agent": "greytHR-automation/1.0"}


def send_discord(action: str, success: bool, reason: str = "", details: str = ""):
    """Send a colour-coded embed: green=success, yellow=skipped, red=failed."""
    if not DISCORD_WEBHOOK_URL:
        return

    now = datetime.now()
    label = ACTION_LABELS.get(action, action)

    if success:
        color, emoji, status = 0x2ECC71, "\u2705", "Success"
    elif reason.startswith("skipped"):
        color, emoji, status = 0xF1C40F, "\u23ED\uFE0F", "Skipped"
    else:
        color, emoji, status = 0xE74C3C, "\u274C", "Failed"

    fields = [
        {"name": "Action", "value": label, "inline": True},
        {"name": "Status", "value": f"{emoji} {status}", "inline": True},
        {"name": "Time", "value": now.strftime("%H:%M:%S"), "inline": True},
    ]
    if reason:
        fields.append({"name": "Reason", "value": reason, "inline": False})
    if details:
        fields.append({"name": "Details", "value": details, "inline": False})

    payload = json.dumps({"embeds": [{
        "title": f"greytHR — {label}",
        "color": color,
        "fields": fields,
        "footer": {"text": now.strftime("%A, %d %B %Y")},
    }]}).encode()

    try:
        _post(payload)
        logger.info("Discord notification sent (%s)", status)
    except Exception as e:
        logger.warning("Failed to send Discord notification: %s", e)


def send_discord_log_file(log_file_path: str | Path, action: str = ""):
    """Send the full log as code-block messages (auto-split at 2000 char limit)."""
    if not DISCORD_WEBHOOK_URL:
        return

    log_path = Path(log_file_path)
    if not log_path.exists() or log_path.stat().st_size == 0:
        return

    try:
        text = log_path.read_text(encoding="utf-8", errors="replace")
        label = ACTION_LABELS.get(action, action)
        header = f"**Log — {label}** ({datetime.now():%Y-%m-%d %H:%M})"

        # Split into chunks that fit in Discord's 2000-char limit
        chunks = _split_lines(text, max_chars=1900)
        for i, chunk in enumerate(chunks):
            prefix = f"{header}\n" if i == 0 else ""
            _post_text(f"{prefix}```\n{chunk}```")

        logger.info("Discord log sent as %d code block(s)", len(chunks))
    except Exception as e:
        logger.warning("Failed to send log to Discord: %s", e)


# ── internal helpers ─────────────────────────────────────────────

def _split_lines(text: str, max_chars: int) -> list[str]:
    """Split text by lines into chunks no larger than max_chars."""
    chunks, current = [], ""
    for line in text.splitlines(keepends=True):
        if len(current) + len(line) > max_chars and current:
            chunks.append(current)
            current = ""
        current += line
    if current:
        chunks.append(current)
    return chunks


def _post_text(content: str):
    """Send a plain text message to Discord."""
    _post(json.dumps({"content": content}).encode())


def _post(data: bytes):
    """Low-level POST to the Discord webhook."""
    req = urllib.request.Request(DISCORD_WEBHOOK_URL, data=data, headers=_HEADERS, method="POST")
    with urllib.request.urlopen(req, timeout=10) as resp:
        if resp.status not in (200, 204):
            logger.warning("Discord returned status %d", resp.status)
