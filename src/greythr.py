"""
Playwright automation for greytHR portal (v3, Angular + Web Components).

greytHR v3 uses Shadow DOM extensively (gt-button, gt-calendar, etc.).
Playwright's locator() auto-pierces shadow DOM; for deeper traversal
we use page.evaluate() with recursive shadowRoot walks.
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

# Reusable JS: recursively collect day numbers from calendar cells
# that match a given inner selector, traversing shadow DOMs.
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

# Reusable JS: find "Month YYYY" text in calendar header, piercing shadow DOM.
_JS_GET_CALENDAR_HEADER = """
() => {
    const MONTH_YEAR = /^[A-Z][a-z]+\\s+\\d{4}$/;

    // Check gt-calendar-control first (direct + shadow)
    for (const ctrl of document.querySelectorAll('gt-calendar-control')) {
        const root = ctrl.shadowRoot || ctrl;
        for (const s of root.querySelectorAll('span')) {
            const t = s.textContent.trim();
            if (MONTH_YEAR.test(t)) return t;
        }
    }

    // Fallback: search all shadow roots
    for (const el of document.querySelectorAll('*')) {
        if (!el.shadowRoot) continue;
        for (const s of el.shadowRoot.querySelectorAll('span')) {
            const t = s.textContent.trim();
            if (MONTH_YEAR.test(t)) return t;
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
        if self.context:
            self.context.close()
        if self.browser:
            self.browser.close()
        if self.playwright:
            self.playwright.stop()
        logger.info("Browser stopped")

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, *exc):
        self.stop()

    # ── authentication ────────────────────────────────────────────

    def login(self):
        """Log in with Employee ID + password."""
        logger.info("Navigating to %s", GREYTHR_URL)
        self.page.goto(GREYTHR_URL, wait_until="networkidle")

        self.page.wait_for_selector("input#username", state="visible")
        self.page.fill("input#username", GREYTHR_EMPLOYEE_ID)
        logger.info("Entered Employee ID")

        self.page.fill("input#password", GREYTHR_PASSWORD)
        logger.info("Entered password")

        self.page.click('button[type="submit"]')
        self.page.wait_for_load_state("networkidle")
        logger.info("Login submitted - waiting for dashboard")

        try:
            self.page.wait_for_selector("gt-attendance-info", timeout=20000)
            # Give shadow DOM buttons time to render inside the widget
            self.page.wait_for_timeout(2000)
            logger.info("Dashboard loaded - attendance widget found")
        except Exception:
            self.page.screenshot(path="logs/login_debug.png")
            logger.warning("Dashboard verification uncertain - screenshot saved")

    # ── attendance actions ────────────────────────────────────────

    def sign_in(self) -> bool:
        return self._click_attendance_button("Sign In")

    def sign_out(self) -> bool:
        return self._click_attendance_button("Sign Out")

    def is_signed_in(self) -> bool:
        """True if 'Sign Out' button is visible (already clocked in)."""
        return self._has_attendance_button("Sign Out")

    def is_signed_out(self) -> bool:
        """True if 'Sign In' button is visible (not yet clocked in)."""
        return self._has_attendance_button("Sign In")

    def _has_attendance_button(self, text: str) -> bool:
        """Check if an attendance button with the given text exists inside gt-attendance-info.
        Scoped to the attendance widget to avoid false positives from other gt-button elements."""
        try:
            result = self.page.evaluate(f"""
                () => {{
                    // Scope search to the attendance widget only
                    const widget = document.querySelector('gt-attendance-info');
                    const roots = widget ? [widget] : [document];
                    const found = [];

                    for (const root of roots) {{
                        for (const gtBtn of root.querySelectorAll('gt-button')) {{
                            const btn = gtBtn.shadowRoot?.querySelector('button');
                            if (btn) found.push(btn.textContent.trim());
                        }}
                        // Also walk shadow roots inside the widget
                        if (root.shadowRoot) {{
                            for (const gtBtn of root.shadowRoot.querySelectorAll('gt-button')) {{
                                const btn = gtBtn.shadowRoot?.querySelector('button');
                                if (btn) found.push(btn.textContent.trim());
                            }}
                        }}
                    }}
                    return {{ found: found, match: found.includes('{text}') }};
                }}
            """)
            logger.info("Attendance buttons found: %s | looking for '%s' -> %s",
                        result.get("found", []), text, result.get("match", False))
            return result.get("match", False)
        except Exception as e:
            logger.warning("_has_attendance_button('%s') error: %s", text, e)
            return False

    def _click_attendance_button(self, action_text: str) -> bool:
        """Click Sign In / Sign Out inside the Shadow DOM attendance widget."""

        # Strategy 1: Playwright locator scoped to attendance widget (5s timeout)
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
            logger.debug("Locator strategy failed for '%s': %s", action_text, e)

        # Strategy 2: JS shadow DOM traversal (scoped to attendance widget)
        try:
            clicked = self.page.evaluate(f"""
                () => {{
                    const widget = document.querySelector('gt-attendance-info');
                    const roots = widget ? [widget] : [document];
                    for (const root of roots) {{
                        for (const gtBtn of root.querySelectorAll('gt-button')) {{
                            const btn = gtBtn.shadowRoot?.querySelector('button');
                            if (btn && btn.textContent.trim() === '{action_text}') {{
                                btn.click();
                                return true;
                            }}
                        }}
                        if (root.shadowRoot) {{
                            for (const gtBtn of root.shadowRoot.querySelectorAll('gt-button')) {{
                                const btn = gtBtn.shadowRoot?.querySelector('button');
                                if (btn && btn.textContent.trim() === '{action_text}') {{
                                    btn.click();
                                    return true;
                                }}
                            }}
                        }}
                    }}
                    return false;
                }}
            """)
            if clicked:
                logger.info("Clicked '%s' via JS shadow traversal", action_text)
                self.page.wait_for_load_state("networkidle")
                return True
        except Exception as e:
            logger.warning("JS fallback failed for '%s': %s", action_text, e)

        self.page.screenshot(path=f"logs/{action_text.lower().replace(' ', '_')}_debug.png")
        logger.error("Could not find '%s' button - screenshot saved", action_text)
        return False

    # ── holiday / leave scraping ─────────────────────────────────

    def get_holidays(self) -> list[str]:
        """
        Scrape holidays. Tries:
          1. Dashboard "Upcoming Holidays" widget (short dates like "19 Mar")
          2. Leave Calendar page (circle-pale-pink / circle-pale-yellow cells)
        """
        holidays = self._scrape_dashboard_holidays()
        if holidays:
            return holidays

        # Fallback: Leave Calendar page
        try:
            holidays = self._scrape_calendar_page(
                ".circle-pale-pink, .circle-pale-yellow, "
                '[class*="circle-pale-pink"], [class*="circle-pale-yellow"]'
            )
        except Exception as e:
            logger.warning("Leave Calendar holiday scrape failed: %s", e)

        return holidays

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
        """Read "Upcoming Holidays" widget on the dashboard home page."""
        holidays = []
        year = date.today().year
        try:
            items = self.page.query_selector_all("li span.text-secondary-400.font-semibold")
            for item in items:
                parsed = self._parse_short_date(item.inner_text().strip(), year)
                if parsed:
                    holidays.append(parsed)
            if holidays:
                logger.info("Scraped %d holidays from dashboard widget", len(holidays))
        except Exception as e:
            logger.warning("Dashboard holiday scrape failed: %s", e)
        return holidays

    def _scrape_calendar_page(self, inner_selector: str) -> list[str]:
        """
        Navigate to Leave Calendar, scrape days matching inner_selector,
        then return to the dashboard. Used for both holidays and leaves.
        """
        url = GREYTHR_URL.rstrip("/") + "/v3/portal/ess/leave/leave-calendar"
        resp = self.page.goto(url, wait_until="networkidle")
        if not resp or not resp.ok:
            logger.warning("Could not load Leave Calendar page")
            return []

        self.page.wait_for_selector("gt-calendar", timeout=15000)
        self.page.wait_for_timeout(1000)

        year, month = self._get_calendar_month_year()
        logger.info("Scanning Leave Calendar for %04d-%02d", year, month)

        days = self.page.evaluate(_JS_SCRAPE_CALENDAR_DAYS, inner_selector)
        results = [f"{year:04d}-{month:02d}-{d:02d}" for d in days]
        logger.info("Found %d matching days in %04d-%02d", len(results), year, month)

        # Return to dashboard
        self.page.goto(GREYTHR_URL.rstrip("/") + "/v3/portal/ess/home", wait_until="networkidle")
        return results

    def _get_calendar_month_year(self) -> tuple[int, int]:
        """Extract (year, month) from the calendar header. Falls back to today."""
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
        """Parse '19 Mar' → '2026-03-19'."""
        match = re.match(r"(\d{1,2})\s+(\w{3})", text.strip())
        if not match:
            return None
        try:
            day_str, month_str = match.groups()
            dt = datetime.strptime(f"{day_str} {month_str} {year}", "%d %b %Y")
            return dt.strftime("%Y-%m-%d")
        except ValueError:
            return None
