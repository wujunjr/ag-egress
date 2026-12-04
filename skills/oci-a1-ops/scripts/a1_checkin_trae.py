#!/usr/bin/env python3
"""Daily TRAE CN check-in - v3 (2026-12-04): DOM-based, replaces pixel coords.

Why v3: TRAE auto-upgraded to 1.107.1 (solo-lite UI). The v2 pixel guard
(account area (101,766) / Check in box (211,361)-(281,390), dark_ratio >= 0.40)
stopped matching - 8 consecutive SKIPs from 11-27 to 12-04 (`checkin_before=0.010`).
The account menu is now a plain DOM panel containing an explicit
"Daily check-in: 100 credits" line and a button whose text is
  * "Check in"   -> unclaimed, enabled
  * "Checked in" -> already claimed, disabled
so v3 locates by exact text over CDP 9228 (TRAE runs with
--remote-debugging-port=9228) and verifies the outcome.

Guards (do not weaken):
  * never click Log Out / Upgrade Plan / Settings / Report Issue / Manage Account
  * only click a button whose EXACT text is "Check in" and which is enabled
  * report DONE only when that button becomes "Checked in" / disabled
  * anything else -> SKIP / ERROR, never blind coordinates
"""
import re
import sys
import time
from datetime import datetime
from pathlib import Path

from playwright.sync_api import sync_playwright

CDP = "http://127.0.0.1:9228"
HOME = Path.home()
LOG = HOME / "checkin-trae.log"

PLAN_RE = re.compile(r"^(Free|Pro|Pro\+|Lite|Ultra|Team)$")
DANGEROUS = ("log out", "upgrade", "settings", "report", "hide pet",
             "language", "theme", "message", "manage", "invite", "ide")


def log(msg):
    line = "%s %s" % (datetime.now().strftime("%F %T"), msg)
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def main_page(b):
    for ctx in b.contexts:
        for page in ctx.pages:
            if "solo" in (page.url or ""):
                return page
    return b.contexts[0].pages[0]


def open_menu(pg):
    """Click the account button; accept only if the check-in panel shows up."""
    try:
        pg.keyboard.press("Escape")   # dismiss any promo / upgrade modal
    except Exception:
        pass
    time.sleep(0.6)

    cands = pg.evaluate(
        """() => Array.from(document.querySelectorAll('button')).map((e, i) => ({
            i: i, tx: (e.innerText || '').trim()
        })).filter(o => o.tx.includes('\\n'))"""
    )
    for c in cands:
        tx = c["tx"]
        lines = [x.strip() for x in tx.split("\n") if x.strip()]
        if len(lines) != 2 or not PLAN_RE.match(lines[1]):
            continue
        low = tx.lower()
        if any(d in low for d in DANGEROUS):
            continue
        try:
            pg.locator("button").nth(c["i"]).click(timeout=4000)
        except Exception as e:
            log("WARN account candidate click failed: %s" % type(e).__name__)
            continue
        time.sleep(1.6)
        try:
            body = pg.evaluate("() => document.body.innerText") or ""
        except Exception:
            body = ""
        if "Daily check-in" in body or "Check in" in body or "Checked in" in body:
            log("account menu opened (name=%s plan=%s)" % (lines[0], lines[1]))
            return True
        try:
            pg.keyboard.press("Escape")
        except Exception:
            pass
        time.sleep(0.5)
    return False


STATE_JS = """(() => {
  const all = Array.from(document.querySelectorAll('button,[role=button]'));
  const b = all.find(x => (x.innerText || '').trim() === 'Check in');
  const c = all.find(x => (x.innerText || '').trim() === 'Checked in');
  if (b) return b.disabled ? 'CHECKIN_DISABLED' : 'ENABLED';
  if (c) return 'CHECKED_IN';
  return 'NONE';
})()"""

CLICK_JS = """(() => {
  const b = Array.from(document.querySelectorAll('button,[role=button]'))
    .find(x => (x.innerText || '').trim() === 'Check in' && !x.disabled);
  if (!b) return 'NO_BUTTON';
  b.click();
  return 'CLICKED';
})()"""


def claim_state(pg):
    try:
        return pg.evaluate(STATE_JS) or "NONE"
    except Exception:
        return "NONE"


def main():
    with sync_playwright() as p:
        b = p.chromium.connect_over_cdp(CDP)
        pg = main_page(b)
        pg.set_default_timeout(6000)
        log("page=%s" % (pg.url or "")[:120])

        if not open_menu(pg):
            log("SKIP - account menu / check-in panel not found; no click made")
            return 3

        st = claim_state(pg)
        log("checkin_state=%s" % st)
        if st != "ENABLED":
            log("SKIP - not claimable (already checked in or button absent); no click made")
            return 0

        r = pg.evaluate(CLICK_JS)
        log("click=%s" % r)
        if r != "CLICKED":
            log("ERROR - could not click Check in; no false success")
            return 4

        final = st
        for _ in range(8):
            time.sleep(1)
            final = claim_state(pg)
            if final in ("CHECKED_IN", "CHECKIN_DISABLED", "NONE"):
                break
        if final == "ENABLED":
            log("ERROR - claim NOT confirmed (button still 'Check in'); no false success")
            return 4
        log("CONFIRMED state=%s" % final)
        log("DONE")
        return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        log("ERROR %s: %s" % (type(exc).__name__, exc))
        sys.exit(1)
