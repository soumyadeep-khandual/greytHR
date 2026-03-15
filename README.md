# greytHR Attendance Automation

Automated daily sign-in and sign-out for greytHR using **Playwright + WebKit**, scheduled via **GitHub Actions**. Includes calendar-aware skip logic for weekends, holidays, and approved leaves, with **Discord notifications**.

## Features

- **Auto sign-in / sign-out** - Playwright drives a headless WebKit browser to click the attendance buttons on your greytHR dashboard
- **Randomized timing** - Configurable jitter window (default ±15 min) so punches don't look robotic
- **Calendar sync** - Scrapes holidays and approved leaves from greytHR's Leave Calendar; falls back to a local JSON cache
- **Smart skip logic** - Automatically skips weekends, company holidays, and approved leave days
- **GitHub Actions scheduling** - Runs Mon–Fri on cron; supports manual `workflow_dispatch` triggers
- **Discord notifications** - Status embeds (success/skipped/failed) + full log as code blocks sent to a private Discord channel

## Quick Start

### 1. Clone & install

```bash
git clone https://github.com/soumyadeep-khandual/greytHR
cd greytHR
pip install -r requirements.txt
playwright install webkit
```

### 2. Configure

Create a `.env` file in the project root (git-ignored):

```env
GREYTHR_URL=https://yourcompany.greythr.com
GREYTHR_EMPLOYEE_ID=your_employee_number
GREYTHR_PASSWORD=your_password
DISCORD_WEBHOOK_URL=https://discord.com/api/webhooks/...
HEADLESS=false
SLOW_MO=300
```

Set `HEADLESS=false` and `SLOW_MO=300` for local testing so you can watch the browser.

### 3. Test locally

```bash
# Check if today should be skipped (safest — no button clicks)
python -m src.main check --no-delay

# Sign in (will click the button!)
python -m src.main sign_in --no-delay

# Sign out
python -m src.main sign_out --no-delay

# Sync holiday cache
python -m src.main sync_holidays
```

### 4. Set up GitHub Actions

Add these **repository secrets** (Settings → Secrets → Actions):

| Secret | Value |
|---|---|
| `GREYTHR_URL` | `https://yourcompany.greythr.com` |
| `GREYTHR_EMPLOYEE_ID` | Your Employee Number |
| `GREYTHR_PASSWORD` | Your password |
| `DISCORD_WEBHOOK_URL` | Discord webhook URL |

The workflows run automatically:

| Workflow | Schedule (UTC) | IST Equivalent |
|---|---|---|
| Sign In | Mon–Fri 04:00 | ~09:30 IST |
| Sign Out | Mon–Fri 13:00 | ~18:30 IST |
| Sync Holidays | Sunday 18:00 | ~23:30 IST |

> GitHub Actions cron can have up to 15 min of delay. The script adds its own random jitter on top.

## Configuration

All settings via environment variables (see `src/config.py`):

| Variable | Default | Description |
|---|---|---|
| `SIGN_IN_JITTER_MINUTES` | `15` | Random delay before sign-in (minutes) |
| `SIGN_OUT_JITTER_MINUTES` | `15` | Random delay before sign-out (minutes) |
| `HEADLESS` | `true` | Run browser without GUI |
| `SLOW_MO` | `100` | Delay between browser actions (ms) |
| `TIMEOUT` | `30000` | Page/element timeout (ms) |

## Project Structure

```
greytHR/
├── .github/workflows/
│   ├── sign-in.yml         # Mon-Fri sign-in
│   ├── sign-out.yml        # Mon-Fri sign-out
│   └── sync-holidays.yml   # Weekly holiday cache refresh + commit
├── src/
│   ├── config.py           # Environment-based configuration
│   ├── greythr.py          # Playwright automation (login, click, scrape)
│   ├── calendar_sync.py    # Holiday/leave skip logic + JSON cache
│   ├── notifier.py         # Discord webhook notifications
│   └── main.py             # CLI entry point
├── config/
│   └── holidays.json       # Holiday cache (auto-updated by sync)
├── logs/                   # Local-only logs (git-ignored)
├── .env                    # Local credentials (git-ignored)
├── requirements.txt
└── README.md
```

## Troubleshooting

- **Button not found** — Check debug screenshots in `logs/` and update selectors in `src/greythr.py` to match your portal.
- **Login fails** — Verify `.env` credentials. This tool assumes Employee ID + password login (not SSO).
- **Discord 403** — Make sure the webhook URL is correct and the channel still exists.
- **Holidays not detected** — The scraper reads the dashboard widget and Leave Calendar page. If your portal uses different CSS classes, update the selectors in `greythr.py`.
