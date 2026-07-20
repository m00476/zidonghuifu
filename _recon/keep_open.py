"""启动可见浏览器+自动登录,开远程调试端口9222,常驻等待用户手动操作。"""
import os
import time
from pathlib import Path
from playwright.sync_api import sync_playwright
import ddddocr

USERDATA = Path(__file__).parent.parent / ".userdata"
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

with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(
        str(USERDATA), headless=False, viewport=None,
        args=["--remote-debugging-port=9222", "--start-maximized"])
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    page.goto("http://180.167.156.35:7071/#/", wait_until="networkidle", timeout=30000)
    page.wait_for_timeout(1500)
    if page.locator("input[type=password]").count() > 0:
        account, password = credentials()
        page.fill("input[type=text] >> nth=0", account)
        page.fill("input[type=password]", password)
        imgs = page.locator("img"); cap = imgs.last
        for i in range(imgs.count()):
            b = imgs.nth(i).bounding_box()
            if b and 60 < b["width"] < 200 and 20 < b["height"] < 80: cap = imgs.nth(i); break
        page.fill("input[type=text] >> nth=1", ocr.classification(cap.screenshot()))
        page.click("button:has-text('登')"); page.wait_for_timeout(3000)
    page.goto("http://180.167.156.35:7071/#/ozon/message", wait_until="networkidle", timeout=30000)
    print("READY: 已登录并打开消息列表页。请在浏览器里手动进入聊天界面。CDP=http://localhost:9222")
    # 常驻30分钟
    for _ in range(360):
        time.sleep(5)
