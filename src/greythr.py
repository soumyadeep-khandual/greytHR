"""
Playwright automation for greytHR portal (v3, Angular + Web Components).

greytHR v3 uses Shadow DOM extensively (gt-button, gt-calendar, etc.).
Standard selectors can't reach inside; we use page.evaluate() with
recursive shadowRoot walks for calendar scraping, and scoped queries
on gt-attendance-info for button detection/clicks.
"""

import logging
import re
from datetime import datetime, date
from playwright.sync_api import sync_playwright, Page, Browser, BrowserContext

from src.config import (
    GREYTHR_URL,
    GREYTHR_EMPLOYEE_ID,
    GREYTHR_PASSWORD,
    HEADLESS,
    SLOW_MO,
    TIMEOUT,
)

logger = logging.getLogger(__name__)

# ── Reusable JS snippets ─────────────────────────────────────────

# Collect all button labels inside gt-attendance-info (pierces shadow DOM).
# Returns e.g. ["Sign In"] or ["Sign Out"].
_JS_ATTENDANCE_BUTTONS = """
() => {
    const widget = document.querySelector('gt-attendance-info');
    if (!widget) return [];
    const labels = [];
    function scan(root) {
        for (const gtBtn of root.querySelectorAll('gt-button')) {
            const btn = gtBtn.shadowRoot?.querySelector('button');
            if (btn) labels.push(btn.textContent.trim());
        }
        if (root.shadowRoot) scan(root.shadowRoot);
    }
    scan(widget);
    return labels;
}
"""

# Click a button by label inside gt-attendance-info. Returns true if clicked.
_JS_CLICK_ATTENDANCE = """
(targetText) => {
    const widget = document.querySelector('gt-attendance-info');
    if (!widget) return false;
    function scan(root) {
        for (const gtBtn of root.querySelectorAll('gt-button')) {
            const btn = gtBtn.shadowRoot?.querySelector('button');
            if (btn && btn.textContent.trim() === targetText) {
                btn.click();
                return true;
            }
        }
        if (root.shadowRoot) return scan(root.shadowRoot);
        return false;
    }
    return scan(widget);
}
"""

# Recursively collect day numbers from calendar cells matching a selector.
_JS_SCRAPE_CALENDAR_DAYS = """
(innerSelector) => {
    const results = [];
    function walk(root) {
        for (const cell of root.querySelectorAll('.tol-calendar-cell')) {
            if (!cell.querySelector(innerSelector)) continue;
            const span = cell.querySelector('span.is-in-month, span[class*="is-in-month"]');
            if (!span) continue;
            const d = span.textContent.trim();
            if (/^\\d{1,2}$/.test(d)) results.push(parseInt(d, 10));
        }
        for (const el of root.querySelectorAll('*')) {
            if (el.shadowRoot) walk(el.shadowRoot);
        }
    }
    walk(document);
    return results;
}
"""

# Find "Month YYYY" text in gt-calendar-control, piercing shadow DOM.
_JS_GET_CALENDAR_HEADER = """
() => {
    const re = /^[A-Z][a-z]+\\s+\\d{4}$/;
    for (const ctrl of document.querySelectorAll('gt-calendar-control')) {
        const root = ctrl.shadowRoot || ctrl;
        for (const s of root.querySelectorAll('span')) {
            const t = s.textContent.trim();
            if (re.test(t)) return t;
        }
    }
    return null;
}
"""


class GreytHRClient:
    """Automates greytHR sign-in/sign-out and calendar scraping."""

    def __init__(self):
        self.playwright = None
        self.browser: Browser | None = None
        self.context: BrowserContext | None = None
        self.page: Page | None = None

    # ── lifecycle ─────────────────────────────────────────────────

    def start(self):
        self.playwright = sync_playwright().start()
        self.browser = self.playwright.webkit.launch(headless=HEADLESS, slow_mo=SLOW_MO)
        self.context = self.browser.new_context(
            viewport={"width": 1280, "height": 720},
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
        )
        self.context.set_default_timeout(TIMEOUT)
        self.page = self.context.new_page()
        logger.info("Browser started (headless=%s)", HEADLESS)

    def stop(self):
        for cleanup in [
            lambda: self.context and self.context.close(),
            lambda: self.browser and self.browser.close(),
            lambda: self.playwright and self.playwright.stop(),
        ]:
            try:
                cleanup()
            except Exception:
                pass
        logger.info("Browser stopped")

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, *exc):
        self.stop()

    # ── authentication ────────────────────────────────────────────

    def login(self):
        """Log in with Employee ID + password and wait for dashboard."""
        logger.info("Navigating to %s", GREYTHR_URL)
        self.page.goto(GREYTHR_URL, wait_until="networkidle")

        self.page.wait_for_selector("input#username", state="visible")
        self.page.fill("input#username", GREYTHR_EMPLOYEE_ID)
        self.page.fill("input#password", GREYTHR_PASSWORD)
        logger.info("Credentials entered")

        self.page.click('button[type="submit"]')
        self.page.wait_for_load_state("networkidle")

        try:
            self.page.wait_for_selector("gt-attendance-info", timeout=20000)
            self.page.wait_for_timeout(2000)  # let shadow DOM buttons render
            logger.info("Dashboard loaded")
        except Exception:
            self.page.screenshot(path="logs/login_debug.png")
            logger.warning("Dashboard verification uncertain - screenshot saved")

    # ── attendance state checks ───────────────────────────────────

    def _get_attendance_buttons(self) -> list[str]:
        """Return button labels visible in the attendance widget (e.g. ['Sign In'])."""
        try:
            return self.page.evaluate(_JS_ATTENDANCE_BUTTONS)
        except Exception as e:
            logger.warning("Failed to read attendance buttons: %s", e)
            return []

    def is_signed_in(self) -> bool:
        """True if 'Sign Out' button is visible (already clocked in)."""
        buttons = self._get_attendance_buttons()
        logger.info("Attendance buttons: %s", buttons)
        return "Sign Out" in buttons

    def is_signed_out(self) -> bool:
        """True if 'Sign In' button is visible (not yet clocked in)."""
        buttons = self._get_attendance_buttons()
        logger.info("Attendance buttons: %s", buttons)
        return "Sign In" in buttons

    # ── attendance actions ────────────────────────────────────────

    def sign_in(self) -> bool:
        return self._click_attendance_button("Sign In")

    def sign_out(self) -> bool:
        return self._click_attendance_button("Sign Out")

    def _click_attendance_button(self, action_text: str) -> bool:
        """Click Sign In / Sign Out inside the attendance widget."""

        # Strategy 1: JS click (instant, no timeout risk)
        try:
            if self.page.evaluate(_JS_CLICK_ATTENDANCE, action_text):
                logger.info("Clicked '%s' via JS", action_text)
                self.page.wait_for_load_state("networkidle")
                return True
        except Exception as e:
            logger.debug("JS click failed for '%s': %s", action_text, e)

        # Strategy 2: Playwright locator (5s timeout, auto-pierces shadow DOM)
        try:
            btn = self.page.locator(
                f"gt-attendance-info gt-button button:has-text('{action_text}')"
            )
            btn.first.wait_for(state="visible", timeout=5000)
            btn.first.click()
            logger.info("Clicked '%s' via Playwright locator", action_text)
            self.page.wait_for_load_state("networkidle")
            return True
        except Exception as e:
            logger.debug("Locator click failed for '%s': %s", action_text, e)

        self.page.screenshot(path=f"logs/{action_text.lower().replace(' ', '_')}_debug.png")
        logger.error("Could not find '%s' button - screenshot saved", action_text)
        return False

    # ── holiday / leave scraping ─────────────────────────────────

    def get_holidays(self) -> list[str]:
        """Scrape holidays from dashboard widget, falling back to Leave Calendar."""
        holidays = self._scrape_dashboard_holidays()
        if holidays:
            return holidays

        try:
            return self._scrape_calendar_page(
                ".circle-pale-pink, .circle-pale-yellow, "
                '[class*="circle-pale-pink"], [class*="circle-pale-yellow"]'
            )
        except Exception as e:
            logger.warning("Leave Calendar holiday scrape failed: %s", e)
            return []

    def get_approved_leaves(self) -> list[str]:
        """Scrape approved leave dates from the Leave Calendar (current month)."""
        try:
            return self._scrape_calendar_page(
                ".tol-calendar-cell-leave-count, "
                '[class*="tol-calendar-cell-leave-count"]'
            )
        except Exception as e:
            logger.error("Failed to scrape leaves: %s", e)
            return []

    def _scrape_dashboard_holidays(self) -> list[str]:
        """Read "Upcoming Holidays" widget on the dashboard."""
        year = date.today().year
        holidays = []
        try:
            for item in self.page.query_selector_all("li span.text-secondary-400.font-semibold"):
                parsed = self._parse_short_date(item.inner_text().strip(), year)
                if parsed:
                    holidays.append(parsed)
            if holidays:
                logger.info("Scraped %d holidays from dashboard", len(holidays))
        except Exception as e:
            logger.warning("Dashboard holiday scrape failed: %s", e)
        return holidays

    def _scrape_calendar_page(self, inner_selector: str) -> list[str]:
        """Navigate to Leave Calendar, scrape matching days, return to dashboard."""
        url = GREYTHR_URL.rstrip("/") + "/v3/portal/ess/leave/leave-calendar"
        resp = self.page.goto(url, wait_until="networkidle")
        if not resp or not resp.ok:
            logger.warning("Could not load Leave Calendar page")
            return []

        self.page.wait_for_selector("gt-calendar", timeout=15000)
        self.page.wait_for_timeout(1000)

        year, month = self._get_calendar_month_year()
        logger.info("Scanning calendar for %04d-%02d", year, month)

        days = self.page.evaluate(_JS_SCRAPE_CALENDAR_DAYS, inner_selector)
        results = [f"{year:04d}-{month:02d}-{d:02d}" for d in days]
        logger.info("Found %d matching days", len(results))

        self.page.goto(GREYTHR_URL.rstrip("/") + "/v3/portal/ess/home", wait_until="networkidle")
        return results

    def _get_calendar_month_year(self) -> tuple[int, int]:
        """Extract (year, month) from calendar header. Falls back to today."""
        try:
            text = self.page.evaluate(_JS_GET_CALENDAR_HEADER)
            if text:
                dt = datetime.strptime(text, "%B %Y")
                return dt.year, dt.month
        except Exception as e:
            logger.warning("Failed to parse calendar header: %s", e)
        today = date.today()
        return today.year, today.month

    # ── utilities ────────────────────────────────────────────────

    @staticmethod
    def _parse_short_date(text: str, year: int) -> str | None:
        """Parse '19 Mar' -> '2026-03-19'."""
        m = re.match(r"(\d{1,2})\s+(\w{3})", text.strip())
        if not m:
            return None
        try:
            dt = datetime.strptime(f"{m.group(1)} {m.group(2)} {year}", "%d %b %Y")
            return dt.strftime("%Y-%m-%d")
        except ValueError:
            return None
