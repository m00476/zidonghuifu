"""探测: shoplist接口分页能力 + 左侧列表是否滚动懒加载。"""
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

    n0 = page.locator(cfg["selectors"]["shop_list_item"]).count()
    print("初始可见 li 数:", n0)

    # (1) 用页面 fetch 调接口加大 size, 看是否一次返回全部174 (复用页面鉴权)
    api_probe = page.evaluate("""async (user) => {
        const url = `/shopeeApi/ozon/conversations/shoplist?page=1&size=300&type=0&user=${encodeURIComponent(user)}`;
        try {
            const r = await fetch(url, {credentials:'include'});
            const j = await r.json();
            const res = j?.results?.results || [];
            return {ok:true, count:j?.results?.count, returned:res.length,
                    first:res[0]?.name, last:res[res.length-1]?.name,
                    unreadNonZero: res.filter(x=>(x.unread||0)>0).length};
        } catch(e) { return {ok:false, err:String(e)}; }
    }""", cfg["account"]["username"])
    print("接口 size=300 探测:", api_probe)

    # (2) 滚动左侧列表底部, 看 li 是否增加(懒加载)
    page.eval_on_selector(".shopList", "el => el.scrollTop = el.scrollHeight")
    page.wait_for_timeout(2500)
    n1 = page.locator(cfg["selectors"]["shop_list_item"]).count()
    print("滚动到底后 li 数:", n1, "(增加了", n1-n0, ")")
    # 再滚一次
    page.eval_on_selector(".shopList", "el => el.scrollTop = el.scrollHeight")
    page.wait_for_timeout(2500)
    n2 = page.locator(cfg["selectors"]["shop_list_item"]).count()
    print("再次滚动后 li 数:", n2, "(增加了", n2-n1, ")")
    ctx.close()
