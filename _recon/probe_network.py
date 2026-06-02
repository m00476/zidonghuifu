"""抓控制台加载时的网络响应, 找带店铺列表/未读数的接口。"""
import json, sys
from pathlib import Path
from playwright.sync_api import sync_playwright
import ddddocr
sys.path.insert(0, str(Path(__file__).parent.parent))
from core.config_loader import load_config

cfg = load_config(str(Path(__file__).parent.parent / "config.yaml"))
ocr = ddddocr.DdddOcr(show_ad=False)
hits = []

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

def on_response(resp):
    url = resp.url
    ct = resp.headers.get("content-type", "")
    if "json" not in ct: return
    try:
        body = resp.text()
    except Exception:
        return
    # 只关注含 Ozon-8 店铺名 或 unread/未读 字样的响应
    if ("Ozon-8" in body or "unread" in body.lower() or "未读" in body
            or "noreply" in body.lower() or "unreply" in body.lower()):
        hits.append({"url": url, "len": len(body), "sample": body[:1500]})

with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(
        str(Path(__file__).parent.parent / ".userdata"), headless=True,
        viewport={"width":1600,"height":900})
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    login(page)
    page.on("response", on_response)
    page.goto(cfg["site"]["console_url"], wait_until="networkidle", timeout=30000)
    page.wait_for_selector(cfg["selectors"]["shop_list_item"], timeout=20000)
    page.wait_for_timeout(4000)
    out = Path(__file__).parent / "network_hits.json"
    out.write_text(json.dumps(hits, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"matched {len(hits)} json responses:")
    for h in hits:
        print("URL:", h["url"], "len:", h["len"])
    ctx.close()
