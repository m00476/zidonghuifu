"""验证2: 真实键入(press_sequentially)+Enter 触发店铺搜索, 观察列表与网络。"""
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright
import ddddocr
sys.path.insert(0, str(Path(__file__).parent.parent))
from core.config_loader import load_config

cfg = load_config(str(Path(__file__).parent.parent / "config.yaml"))
ocr = ddddocr.DdddOcr(show_ad=False)
net = []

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

with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(
        str(Path(__file__).parent.parent / ".userdata"), headless=True,
        viewport={"width":1600,"height":900})
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    login(page)
    page.on("request", lambda r: net.append(r.url) if "shoplist" in r.url or "conversations" in r.url else None)
    page.goto(cfg["site"]["console_url"], wait_until="networkidle", timeout=30000)
    page.wait_for_selector(cfg["selectors"]["shop_list_item"], timeout=20000)
    page.wait_for_timeout(2000)
    sel_li = cfg["selectors"]["shop_list_item"]
    sb = cfg["selectors"]["shop_search"]

    target = "Ozon-869"  # 已知未读、不在可见前50
    net.clear()
    box = page.locator(sb)
    box.click()
    box.press_sequentially(target, delay=80)
    page.wait_for_timeout(2000)
    after_type = [page.locator(sel_li).nth(i).inner_text().strip() for i in range(page.locator(sel_li).count())]
    print(f"键入后列表({len(after_type)}): {after_type[:8]} | 目标在内: {target in after_type}")
    box.press("Enter")
    page.wait_for_timeout(2500)
    after_enter = [page.locator(sel_li).nth(i).inner_text().strip() for i in range(page.locator(sel_li).count())]
    print(f"回车后列表({len(after_enter)}): {after_enter[:8]} | 目标在内: {target in after_enter}")
    print("期间 shoplist/conversations 请求:")
    for u in net[-6:]:
        print("  ", u)
    ctx.close()
