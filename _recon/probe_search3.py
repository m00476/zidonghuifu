"""验证3: 搜索后DOM出现什么(下拉/候选), 以及 shop_name 搜索响应内容。"""
import sys, json
from pathlib import Path
from playwright.sync_api import sync_playwright
import ddddocr
sys.path.insert(0, str(Path(__file__).parent.parent))
from core.config_loader import load_config

cfg = load_config(str(Path(__file__).parent.parent / "config.yaml"))
ocr = ddddocr.DdddOcr(show_ad=False)
resp_bodies = []

def login(page):
    page.goto(cfg["site"]["login_url"], wait_until="networkidle", timeout=30000)
    page.wait_for_timeout(1500)
    if page.locator("input[type=password]").count() == 0: return
    page.fill("input[type=text] >> nth=0", cfg["account"]["username"])
    page.fill("input[type=password]", cfg["account"]["password"])
    imgs = page.locator("img"); cap = imgs.last
    for i in range(imgs.count()):
        b = imgs.nth(i).bounding_box()
        if b and 60 < b["width"] < 200 and 20 < b["height"] < 80: cap = imgs.nth(i); break
    page.fill("input[type=text] >> nth=1", ocr.classification(cap.screenshot()))
    page.click("button:has-text('登')"); page.wait_for_timeout(3000)

def on_resp(r):
    if "shop_name=" in r.url:
        try: resp_bodies.append(r.text()[:600])
        except Exception: pass

with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(
        str(Path(__file__).parent.parent / ".userdata"), headless=True,
        viewport={"width":1600,"height":900})
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    login(page)
    page.on("response", on_resp)
    page.goto(cfg["site"]["console_url"], wait_until="networkidle", timeout=30000)
    page.wait_for_selector(cfg["selectors"]["shop_list_item"], timeout=20000)
    page.wait_for_timeout(2000)

    box = page.locator(cfg["selectors"]["shop_search"])
    box.click(); box.press_sequentially("Ozon-869", delay=80)
    page.wait_for_timeout(2500)

    # 搜索响应内容
    print("shop_name搜索响应:", resp_bodies[-1] if resp_bodies else "(无)")

    # 扫描可能的下拉/候选容器
    probe = page.evaluate("""() => {
        const sels = ['.el-autocomplete-suggestion','.el-select-dropdown','.el-popper',
                      '.shopList ul li','ul li'];
        const out = {};
        for (const s of sels) {
            const els = [...document.querySelectorAll(s)].filter(e=>e.offsetParent!==null);
            out[s] = els.slice(0,6).map(e=>(e.innerText||'').trim().slice(0,30)).filter(Boolean);
        }
        // 任何含 869 的可见元素
        out['has869'] = [...document.querySelectorAll('*')].filter(e=>e.offsetParent!==null
            && (e.children.length===0) && /Ozon-869/.test(e.innerText||'')).map(e=>e.tagName+'.'+e.className).slice(0,5);
        return out;
    }""")
    print(json.dumps(probe, ensure_ascii=False, indent=1))
    ctx.close()
