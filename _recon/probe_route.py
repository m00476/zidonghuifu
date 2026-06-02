"""验证: 路由拦截把 shoplist 的 size=50 改写为 size=300, 看 DOM 是否渲染全部174 li。"""
import sys, re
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
    if page.locator("input[type=password]").count() == 0: return
    page.fill("input[type=text] >> nth=0", cfg["account"]["username"])
    page.fill("input[type=password]", cfg["account"]["password"])
    imgs = page.locator("img"); cap = imgs.last
    for i in range(imgs.count()):
        b = imgs.nth(i).bounding_box()
        if b and 60 < b["width"] < 200 and 20 < b["height"] < 80: cap = imgs.nth(i); break
    page.fill("input[type=text] >> nth=1", ocr.classification(cap.screenshot()))
    page.click("button:has-text('登')"); page.wait_for_timeout(3000)

def handle(route):
    req = route.request
    if "conversations/shoplist" in req.url and "shop_name=" not in req.url:
        new_url = re.sub(r"size=\d+", "size=300", req.url)
        route.continue_(url=new_url)
    else:
        route.continue_()

with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(
        str(Path(__file__).parent.parent / ".userdata"), headless=True,
        viewport={"width":1600,"height":900})
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    login(page)
    page.route("**/conversations/shoplist*", handle)
    page.goto(cfg["site"]["console_url"], wait_until="networkidle", timeout=30000)
    page.wait_for_selector(cfg["selectors"]["shop_list_item"], timeout=20000)
    page.wait_for_timeout(3000)
    n = page.locator(cfg["selectors"]["shop_list_item"]).count()
    print("拦截size=300后 DOM 渲染 li 数:", n)
    # 抽查一个原本第50名之后的店铺是否可见可点
    names = [page.locator(cfg["selectors"]["shop_list_item"]).nth(i).inner_text().strip() for i in range(n)]
    print("是否含 Ozon-869:", "Ozon-869" in names, "| 末尾示例:", names[-5:] if names else [])
    ctx.close()
