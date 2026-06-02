"""验证: 用店铺搜索框能否调出"可见50之外"的未读店铺并选中。"""
import sys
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

with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(
        str(Path(__file__).parent.parent / ".userdata"), headless=True,
        viewport={"width":1600,"height":900})
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    login(page)
    page.goto(cfg["site"]["console_url"], wait_until="networkidle", timeout=30000)
    page.wait_for_selector(cfg["selectors"]["shop_list_item"], timeout=20000)
    page.wait_for_timeout(2000)

    # 取全量列表, 找一个不在可见前50的店铺名
    full = page.evaluate("""async (user) => {
        const url = `/shopeeApi/ozon/conversations/shoplist?page=1&size=300&type=0&user=${encodeURIComponent(user)}`;
        const r = await fetch(url, {credentials:'include'}); const j = await r.json();
        return (j?.results?.results||[]).map(x=>({n:x.name,u:x.unread||0}));
    }""", cfg["account"]["username"])
    visible = [page.locator(cfg["selectors"]["shop_list_item"]).nth(i).inner_text().strip()
               for i in range(page.locator(cfg["selectors"]["shop_list_item"]).count())]
    beyond = next((x["n"] for x in full if x["n"] not in visible and x["u"] > 0), None)
    beyond_any = next((x["n"] for x in full if x["n"] not in visible), None)
    target = beyond or beyond_any
    print(f"全量{len(full)}店, 可见{len(visible)}店, 测试目标(不在可见内): {target} (unread店示例)")

    sb = cfg["selectors"]["shop_search"]
    page.fill(sb, target)
    page.wait_for_timeout(2500)
    after = [page.locator(cfg["selectors"]["shop_list_item"]).nth(i).inner_text().strip()
             for i in range(page.locator(cfg["selectors"]["shop_list_item"]).count())]
    print(f"搜索 '{target}' 后列表({len(after)}): {after[:10]}")
    print("目标是否出现在列表:", target in after)
    ctx.close()
