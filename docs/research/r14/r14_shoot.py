"""R14 / COP-66 — screenshot the prototype at desktop and phone widths, light and dark.

Needs: pip install playwright (uses the installed Chrome via channel="chrome", no browser download).
Run the prototype on :8599 first, then:  python docs/research/r14/r14_shoot.py docs/research/r14
"""
import sys
from playwright.sync_api import sync_playwright
out = sys.argv[1]
base = "http://localhost:8599"
shots = [
    ("desk_light", "/", dict(viewport={"width": 1280, "height": 760}), "light"),
    ("desk_dark", "/", dict(viewport={"width": 1280, "height": 760}), "dark"),
    ("phone_light", "/", dict(viewport={"width": 375, "height": 812}, device_scale_factor=2, is_mobile=True, has_touch=True), "light"),
    ("phone_settings_dark", "/settings", dict(viewport={"width": 375, "height": 812}, device_scale_factor=2, is_mobile=True, has_touch=True), "dark"),
]
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome")
    for name, path, ctx_kw, scheme in shots:
        ctx = b.new_context(color_scheme=scheme, **ctx_kw)
        pg = ctx.new_page()
        pg.goto(base + path)
        pg.wait_for_selector("[data-testid=stVerticalBlockBorderWrapper], [data-testid=stSegmentedControl], h1", timeout=30000)
        pg.wait_for_timeout(1500)
        sw = pg.evaluate("[document.documentElement.scrollWidth, window.innerWidth]")
        sel = pg.locator("[data-testid=stSelectbox]").count()
        print(name, "scrollWidth/innerWidth", sw, "selectboxes", sel)
        pg.screenshot(path=f"{out}/{name}.png", full_page=True)
        ctx.close()
    b.close()
