# greytHR Attendance Automation

Automated daily sign-in and sign-out for greytHR using **Playwright + WebKit**, scheduled via **GitHub Actions**. Includes calendar-aware skip logic for weekends, holidays, and approved leaves.

## Features

- **Auto sign-in / sign-out** — Playwright drives a headless WebKit browser to click the attendance buttons on your greytHR dashboard
- **Randomized timing** — Configurable jitter window (default ±15 min) so punches don't look robotic
- **Calendar sync** — Scrapes holidays and approved leaves from greytHR; falls back to a local JSON cache
- **Smart skip logic** — Automatically skips weekends, company holidays, and your approved leave days
- **GitHub Actions scheduling** — Runs Mon–Fri on cron; also supports manual `workflow_dispatch` triggers
- **Auto-committed logs** — Every run appends to `logs/YYYY-MM-DD.log` and `logs/summary.csv`, then commits to the repo

## Quick Start

### 1. Clone & install locally

```bash
git clone <your-repo-url>
cd greytHR
pip install -r requirements.txt
playwright install webkit
```

### 2. Configure credentials

Create a `.env` file in the project root (this file is git-ignored):

```env
GREYTHR_URL=https://yourcompany.greythr.com
GREYTHR_EMPLOYEE_ID=your_employee_number
GREYTHR_PASSWORD=your_password
```

### 3. Test locally

```bash
# Check if today is a working day
python -m src.main check

# Sign in (with --no-delay to skip jitter)
python -m src.main sign_in --no-delay

# Sign out
python -m src.main sign_out --no-delay

# Sync holiday cache
python -m src.main sync_holidays
```

### 4. Set up GitHub Actions

Add these **repository secrets** in your GitHub repo (Settings → Secrets → Actions):

| Secret             | Value                              |
| ------------------ | ---------------------------------- |
| `GREYTHR_URL`      | `https://yourcompany.greythr.com`  |
| `GREYTHR_EMPLOYEE_ID` | Your Employee Number (login ID)  |
| `GREYTHR_PASSWORD` | Your password                      |

The workflows will run automatically:

| Workflow           | Schedule (UTC)       | IST Equivalent |
| ------------------ | -------------------- | -------------- |
| Sign In            | Mon–Fri 04:00 UTC    | ~09:30 IST     |
| Sign Out           | Mon–Fri 13:00 UTC    | ~18:30 IST     |
| Sync Holidays      | Sunday 18:00 UTC     | ~23:30 IST     |

> **Note:** GitHub Actions cron can have up to 15 minutes of delay. The Python script adds its own random jitter on top.

## Configuration

All settings are controlled via environment variables (see `src/config.py`):

| Variable                  | Default | Description                         |
| ------------------------- | ------- | ----------------------------------- |
| `SIGN_IN_BASE_HOUR`      | `9`     | Base hour for sign-in               |
| `SIGN_IN_BASE_MINUTE`    | `30`    | Base minute for sign-in             |
| `SIGN_IN_JITTER_MINUTES` | `15`    | Random jitter ± minutes             |
| `SIGN_OUT_BASE_HOUR`     | `18`    | Base hour for sign-out              |
| `SIGN_OUT_BASE_MINUTE`   | `30`    | Base minute for sign-out            |
| `SIGN_OUT_JITTER_MINUTES`| `15`    | Random jitter ± minutes             |
| `HEADLESS`                | `true`  | Run browser headless                |
| `SLOW_MO`                 | `100`   | Milliseconds between browser actions|
| `TIMEOUT`                 | `30000` | Page/element timeout (ms)           |

## Project Structure

```
greytHR/
├── .github/workflows/
│   ├── sign-in.yml          # Cron: Mon-Fri sign-in + log commit
│   ├── sign-out.yml         # Cron: Mon-Fri sign-out + log commit
│   └── sync-holidays.yml   # Weekly holiday cache refresh
├── src/
│   ├── __init__.py
│   ├── config.py            # Environment-based configuration
│   ├── greythr.py           # Playwright automation (login, clock, scrape)
│   ├── calendar_sync.py     # Holiday/leave logic + fallback cache
│   └── main.py              # CLI entry point
├── config/
│   └── holidays.json        # Holiday cache (auto-updated)
├── logs/
│   ├── YYYY-MM-DD.log       # Daily detailed logs
│   └── summary.csv          # Cumulative one-line-per-action log
├── .env                     # Local credentials (git-ignored)
├── .gitignore
├── requirements.txt
└── README.md
```

## Troubleshooting

- **Button not found** — greytHR UI varies across companies. Check the debug screenshots in `logs/` and update the selectors in `src/greythr.py` to match your portal's button text/IDs.
- **Login fails** — Verify your credentials in `.env`. Some portals use SSO — this tool assumes standard email/password login.
- **Holidays not syncing** — The scraper looks for common greytHR URL paths. If your portal uses different paths, update `holiday_paths` and `leave_paths` in `src/greythr.py`.
