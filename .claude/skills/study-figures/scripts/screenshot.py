import sys
from playwright.sync_api import sync_playwright
url, out = sys.argv[1], sys.argv[2]
with sync_playwright() as p:
    b = p.chromium.launch()
    for w, tag in ((1440, "desk"), (390, "mob")):
        pg = b.new_page(viewport={"width": w, "height": 900}, reduced_motion="reduce")
        msgs = []
        pg.on("console", lambda m: msgs.append(m.type + ": " + m.text))
        pg.on("pageerror", lambda e: msgs.append("ERR " + str(e)))
        pg.goto(url); pg.wait_for_timeout(1800)
        pg.screenshot(path=f"{out}_{tag}.png", full_page=True)
        print(tag, pg.evaluate("document.body.scrollHeight"), pg.evaluate("document.documentElement.scrollWidth"), msgs[:8])
    b.close()
