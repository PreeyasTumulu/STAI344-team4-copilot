"""COP-122: screenshot every page at desktop width and at 375 px, and flag sideways scrolling.

Needs Chrome and `pip install playwright` (uses the installed Chrome, no browser download).
Start the app on the demo data first (docs/endterm/demo-script.md, "Before the demo"), then:

    python scripts/shoot_pages.py docs/endterm/screenshots before   # on main
    python scripts/shoot_pages.py docs/endterm/screenshots after    # on the COP-122 branch

A page whose content is wider than the 375 px screen is printed as "SCROLLS SIDEWAYS".
"""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://localhost:8501"
PAGES = ["", "Onboarding", "Chat", "Today", "Documents", "Settings", "Events", "Vendors", "Traces"]
SIZES = {
    "desktop": dict(viewport={"width": 1280, "height": 800}),
    "375": dict(viewport={"width": 375, "height": 812}, device_scale_factor=2, is_mobile=True, has_touch=True),
}


def main(out_dir: str, label: str) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        for size, ctx_kw in SIZES.items():
            ctx = browser.new_context(**ctx_kw)
            page = ctx.new_page()
            for name in PAGES:
                page.goto(f"{BASE}/{name}")
                page.wait_for_selector("h1", timeout=30000)
                page.wait_for_timeout(1500)
                wide, screen = page.evaluate("[document.documentElement.scrollWidth, window.innerWidth]")
                flag = "SCROLLS SIDEWAYS" if wide > screen else "ok"
                shot = out / f"cop122-{name.lower() or 'home'}-{size}-{label}.png"
                page.screenshot(path=str(shot), full_page=True)
                print(f"{size:8} {name or 'Home':11} {flag:17} {shot}")
            ctx.close()
        browser.close()


if __name__ == "__main__":
    main(*sys.argv[1:3])
