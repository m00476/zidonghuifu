"""临时探测：进消息列表->搜索->打开聊天控制台,抓真实聊天UI结构。"""
import os
import json
from pathlib import Path
from playwright.sync_api import sync_playwright
import ddddocr

OUT = Path(__file__).parent
USERDATA = OUT.parent / ".userdata"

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
    imgs = page.locator("img"); cap = imgs.last
    for i in range(imgs.count()):
        b = imgs.nth(i).bounding_box()
        if b and 60 < b["width"] < 200 and 20 < b["height"] < 80:
            cap = imgs.nth(i); break
    page.fill("input[type=text] >> nth=1", ocr.classification(cap.screenshot()))
    page.click("button:has-text('登')"); page.wait_for_timeout(3500)

def dump(page, name):
    page.screenshot(path=str(OUT / f"{name}.png"), full_page=False)
    sk = page.evaluate(r"""() => {
        function s(el,d,md){if(d>md)return null;
          const c=(el.getAttribute&&el.getAttribute('class'))||'';
          const t=[...el.childNodes].filter(n=>n.nodeType===3).map(n=>n.textContent.trim()).join(' ').slice(0,60);
          const k=[...el.children].map(x=>s(x,d+1,md)).filter(Boolean);
          return {t:el.tagName.toLowerCase(),c:c||undefined,x:t||undefined,k:k.length?k:undefined};}
        return s(document.querySelector('#app')||document.body,0,8);}""")
    (OUT / f"{name}.json").write_text(json.dumps(sk, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{name}: {(OUT/f'{name}.json').stat().st_size} bytes")

with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(str(USERDATA), headless=True,
        viewport={"width":1600,"height":900})
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    login(page)
    page.goto("http://180.167.156.35:7071/#/ozon/message", wait_until="networkidle", timeout=30000)
    page.wait_for_timeout(3000)
    # 点搜索加载店铺
    try:
        page.click("button:has-text('搜索')", timeout=5000); page.wait_for_timeout(3000)
    except Exception as e: print("搜索 err", e)
    dump(page, "list_after_search")
    # 统计表格行
    rows = page.locator("table tbody tr").count()
    print("table rows:", rows)
    # 尝试点 回复消息 (可能弹新窗口)
    try:
        with ctx.expect_page(timeout=8000) as pop:
            page.click("button:has-text('回复消息')", timeout=5000)
        chat = pop.value
        chat.wait_for_load_state("networkidle"); chat.wait_for_timeout(4000)
        print("POPUP URL:", chat.url)
        dump(chat, "chat_console")
    except Exception as e:
        print("回复消息 popup err:", e)
        page.wait_for_timeout(3000)
        print("cur URL:", page.url)
        dump(page, "chat_inline")
    ctx.close()
