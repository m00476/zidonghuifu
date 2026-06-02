"""探测店铺未读指示器的真实信号: 逐店采集 span 计算样式/badge/class。"""
import json, sys
from pathlib import Path
from playwright.sync_api import sync_playwright
import ddddocr
sys.path.insert(0, str(Path(__file__).parent.parent))
from core.config_loader import load_config

cfg = load_config(str(Path(__file__).parent.parent / "config.yaml"))
ocr = ddddocr.DdddOcr(show_ad=False)

def login(page):
    page.goto(cfg["site"]["login_url"], wait_until="networkidle", timeout=30000)
    page.wait_for_timeout(1500)
    if page.locator("input[type=password]").count() == 0:
        return
    page.fill("input[type=text] >> nth=0", cfg["account"]["username"])
    page.fill("input[type=password]", cfg["account"]["password"])
    imgs = page.locator("img"); cap = imgs.last
    for i in range(imgs.count()):
        b = imgs.nth(i).bounding_box()
        if b and 60 < b["width"] < 200 and 20 < b["height"] < 80: cap = imgs.nth(i); break
    page.fill("input[type=text] >> nth=1", ocr.classification(cap.screenshot()))
    page.click("button:has-text('登')"); page.wait_for_timeout(3000)

with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(
        str(Path(__file__).parent.parent / ".userdata"), headless=True,
        viewport={"width":1600,"height":900})
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    login(page)
    page.goto(cfg["site"]["console_url"], wait_until="networkidle", timeout=30000)
    page.wait_for_selector(cfg["selectors"]["shop_list_item"], timeout=20000)
    page.wait_for_timeout(2000)

    data = page.evaluate("""() => {
        const lis = [...document.querySelectorAll('.shopList ul li')];
        return lis.slice(0, 20).map(li => {
            const sp = li.querySelector('span');
            const cs = sp ? getComputedStyle(sp) : null;
            return {
                name: (li.querySelector('div')?.innerText || li.innerText || '').trim(),
                liClass: li.className,
                liHTML: li.outerHTML.slice(0, 200),
                spanClass: sp ? sp.className : null,
                spanText: sp ? sp.innerText : null,
                spanBg: cs ? cs.backgroundColor : null,
                spanDisplay: cs ? cs.display : null,
                spanWH: cs ? (cs.width + 'x' + cs.height) : null,
                spanVisible: sp ? (sp.offsetWidth>0 && sp.offsetHeight>0) : null,
            };
        });
    }""")
    out = Path(__file__).parent / "reddot_probe.json"
    out.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    for d in data:
        print(f"{d['name']:12} liClass={d['liClass']!r:12} spanBg={d['spanBg']} disp={d['spanDisplay']} wh={d['spanWH']} vis={d['spanVisible']} spanCls={d['spanClass']!r}")
    ctx.close()
