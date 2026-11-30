import sys, asyncio
from playwright.sync_api import sync_playwright
url, out = sys.argv[1], sys.argv[2]
steps = sys.argv[3:]  # click:Text | fill:label=value | wait:ms | full
with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    pg = b.new_page(viewport={"width": 1400, "height": 1900})
    pg.on("console", lambda m: print("console:", m.type, m.text[:600]) if m.type == "error" else None)
    pg.goto(url, wait_until="networkidle", timeout=60000)
    for s in steps:
        k, _, v = s.partition(":")
        if k == "click": pg.get_by_role("button", name=v).first.click()
        elif k == "fill": l, _, val = v.partition("="); pg.get_by_label(l, exact=True).fill(val)
        elif k == "wait": pg.wait_for_timeout(int(v))
    pg.screenshot(path=out, full_page=False, animations="disabled", timeout=60000)
    b.close()
