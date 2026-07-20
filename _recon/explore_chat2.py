"""点击 回复消息 入口,定位真正聊天控制台。"""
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
    if page.locator("input[type=password]").count() == 0: return
    account, password = credentials()
    page.fill("input[type=text] >> nth=0", account)
    page.fill("input[type=password]", password)
    imgs = page.locator("img"); cap = imgs.last
    for i in range(imgs.count()):
        b = imgs.nth(i).bounding_box()
        if b and 60 < b["width"] < 200 and 20 < b["height"] < 80: cap = imgs.nth(i); break
    page.fill("input[type=text] >> nth=1", ocr.classification(cap.screenshot()))
    page.click("button:has-text('登')"); page.wait_for_timeout(3500)

with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(str(USERDATA), headless=True, viewport={"width":1600,"height":900})
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    login(page)
    page.goto("http://180.167.156.35:7071/#/ozon/message", wait_until="networkidle", timeout=30000)
    page.wait_for_timeout(3000)
    # 列出所有可见的可点击文本元素(含'回复'/'消息')
    cands = page.evaluate(r"""() => [...document.querySelectorAll('button,a,span,div')]
        .filter(e=>{const t=(e.innerText||'').trim(); return t && t.length<8 && /回复消息/.test(t) && e.offsetParent!==null
            && [...e.children].every(c=>!(c.innerText||'').includes('回复消息'))})
        .map(e=>({tag:e.tagName,cls:e.className,txt:e.innerText.trim()}))""")
    print("回复消息候选:", json.dumps(cands, ensure_ascii=False))
    n_before = len(ctx.pages)
    try:
        page.get_by_text("回复消息", exact=True).first.click(timeout=5000)
    except Exception as e:
        print("click err:", repr(e)[:120])
    page.wait_for_timeout(4000)
    print("pages now:", len(ctx.pages), "urls:", [pg.url for pg in ctx.pages])
    target = ctx.pages[-1]
    target.wait_for_timeout(2000)
    target.screenshot(path=str(OUT/"console.png"), full_page=False)
    sk = target.evaluate(r"""() => {function s(el,d,md){if(d>md)return null;
        const c=(el.getAttribute&&el.getAttribute('class'))||'';
        const t=[...el.childNodes].filter(n=>n.nodeType===3).map(n=>n.textContent.trim()).join(' ').slice(0,60);
        const k=[...el.children].map(x=>s(x,d+1,md)).filter(Boolean);
        return {t:el.tagName.toLowerCase(),c:c||undefined,x:t||undefined,k:k.length?k:undefined};}
        return s(document.querySelector('#app')||document.body,0,9);}""")
    (OUT/"console.json").write_text(json.dumps(sk, ensure_ascii=False, indent=1), encoding="utf-8")
    print("console.json:", (OUT/"console.json").stat().st_size, "bytes; URL:", target.url)
    ctx.close()
