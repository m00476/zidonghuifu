"""临时探测：登录后立即进Ozon消息页dump结构(单次运行,不依赖持久化)。"""
import os
import json
from pathlib import Path
from playwright.sync_api import sync_playwright
import ddddocr

OUT = Path(__file__).parent
USERDATA = OUT.parent / ".userdata"
URL = "http://180.167.156.35:7071/#/ozon/message"

ocr = ddddocr.DdddOcr(show_ad=False)



def credentials():
    account = os.getenv("ERP_USERNAME")
    password = os.getenv("ERP_PASSWORD")
    missing = [
        name
        for name, value in (("ERP_USERNAME", account), ("ERP_PASSWORD", password))
        if not value
    ]
    if missing:
        raise RuntimeError("Missing required environment variables: " + ", ".join(missing))
    return account, password

def login(page):
    page.goto("http://180.167.156.35:7071/#/", wait_until="networkidle", timeout=30000)
    page.wait_for_timeout(1500)
    if page.locator("input[type=password]").count() == 0:
        return
    account, password = credentials()
    page.fill("input[type=text] >> nth=0", account)
    page.fill("input[type=password]", password)
    imgs = page.locator("img")
    cap = imgs.last
    for i in range(imgs.count()):
        b = imgs.nth(i).bounding_box()
        if b and 60 < b["width"] < 200 and 20 < b["height"] < 80:
            cap = imgs.nth(i); break
    code = ocr.classification(cap.screenshot())
    page.fill("input[type=text] >> nth=1", code)
    page.click("button:has-text('登')")
    page.wait_for_timeout(3500)

with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(
        str(USERDATA), headless=True, viewport={"width": 1600, "height": 900})
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    login(page)
    # 检查token存储位置
    storage = page.evaluate("() => ({ls:Object.keys(localStorage), ss:Object.keys(sessionStorage)})")
    print("STORAGE:", storage)
    page.goto(URL, wait_until="networkidle", timeout=30000)
    page.wait_for_timeout(5000)
    print("URL =", page.url)
    page.screenshot(path=str(OUT / "message_page.png"), full_page=False)
    skeleton = page.evaluate(r"""() => {
        function summ(el, d, md){
          if(d>md) return null;
          const cls=(el.getAttribute&&el.getAttribute('class'))||'';
          const txt=[...el.childNodes].filter(n=>n.nodeType===3).map(n=>n.textContent.trim()).join(' ').slice(0,60);
          const kids=[...el.children].map(c=>summ(c,d+1,md)).filter(Boolean);
          return {t:el.tagName.toLowerCase(), c:cls||undefined, x:txt||undefined, k:kids.length?kids:undefined};
        }
        return summ(document.querySelector('#app')||document.body,0,7);
    }""")
    (OUT / "message_skeleton.json").write_text(json.dumps(skeleton, ensure_ascii=False, indent=1), encoding="utf-8")
    print("skeleton bytes:", (OUT / "message_skeleton.json").stat().st_size)
    ctx.close()
