"""
Discord webhook notifier for greytHR automation.
Sends rich embeds and log files as attachments. Silently no-ops if webhook URL is unset.
"""

import json
import logging
import urllib.request
import uuid
from datetime import datetime
from pathlib import Path

from src.config import DISCORD_WEBHOOK_URL

logger = logging.getLogger("greythr-automation")

_USER_AGENT = "greytHR-automation/1.0"

ACTION_LABELS = {
    "sign_in": "Sign In",
    "sign_out": "Sign Out",
    "sync_holidays": "Holiday Sync",
    "check": "Calendar Check",
}

# Status presets: (colour, emoji, label)
_STATUS = {
    "success": (0x2ECC71, "\u2705", "Success"),
    "skipped": (0xF1C40F, "\u23ED\uFE0F", "Skipped"),
    "failed":  (0xE74C3C, "\u274C", "Failed"),
}


def send_discord(action: str, success: bool, reason: str = "", details: str = ""):
    """Send a colour-coded embed: green=success, yellow=skipped, red=failed."""
    if not DISCORD_WEBHOOK_URL:
        return

    now = datetime.now()
    label = ACTION_LABELS.get(action, action)
    key = "success" if success else ("skipped" if reason.startswith("skipped") else "failed")
    color, emoji, status = _STATUS[key]

    fields = [
        {"name": "Action", "value": label, "inline": True},
        {"name": "Status", "value": f"{emoji} {status}", "inline": True},
        {"name": "Time", "value": now.strftime("%H:%M:%S"), "inline": True},
    ]
    if reason:
        fields.append({"name": "Reason", "value": reason, "inline": False})
    if details:
        fields.append({"name": "Details", "value": details, "inline": False})

    payload = {"embeds": [{
        "title": f"greytHR - {label}",
        "color": color,
        "fields": fields,
        "footer": {"text": now.strftime("%A, %d %B %Y")},
    }]}

    try:
        _post(json.dumps(payload).encode(), content_type="application/json")
        logger.info("Discord notification sent (%s)", status)
    except Exception as e:
        logger.warning("Discord notification failed: %s", e)


def send_discord_log_file(log_file_path: str | Path, action: str = ""):
    """Send the log as a .txt file attachment (collapsible preview in Discord)."""
    if not DISCORD_WEBHOOK_URL:
        return

    log_path = Path(log_file_path)
    if not log_path.exists() or log_path.stat().st_size == 0:
        return

    try:
        now = datetime.now()
        label = ACTION_LABELS.get(action, action)
        body, content_type = _build_multipart(
            message=f"**Log - {label}** ({now:%Y-%m-%d %H:%M})",
            filename=f"log-{action}-{now:%Y%m%d-%H%M}.txt",
            file_data=log_path.read_bytes(),
        )
        _post(body, content_type=content_type)
        logger.info("Discord log sent as file attachment")
    except Exception as e:
        logger.warning("Discord log send failed: %s", e)


# ── internal helpers ─────────────────────────────────────────────

def _post(data: bytes, content_type: str):
    """POST to the Discord webhook."""
    req = urllib.request.Request(
        DISCORD_WEBHOOK_URL,
        data=data,
        headers={"Content-Type": content_type, "User-Agent": _USER_AGENT},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        if resp.status not in (200, 204):
            logger.warning("Discord returned status %d", resp.status)


def _build_multipart(message: str, filename: str, file_data: bytes) -> tuple[bytes, str]:
    """Build a multipart/form-data body with a text message and file attachment."""
    boundary = uuid.uuid4().hex
    enc = "utf-8"

    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="content"\r\n\r\n'
        f"{message}\r\n"
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
        f"Content-Type: text/plain; charset={enc}\r\n\r\n"
    ).encode(enc) + file_data + f"\r\n--{boundary}--\r\n".encode(enc)

    return body, f"multipart/form-data; boundary={boundary}"
