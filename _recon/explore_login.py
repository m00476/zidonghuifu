"""临时探测脚本：自动登录(含ddddocr验证码)并抓取内部DOM。仅侦察用。"""
import os
import json, base64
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

with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(
        str(USERDATA), headless=True, viewport={"width": 1600, "height": 900}
    )
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    page.goto(URL, wait_until="networkidle", timeout=30000)
    page.wait_for_timeout(2000)

    # 是否已登录(无密码框=已登录)
    logged_in = page.locator("input[type=password]").count() == 0

    if not logged_in:
        account, password = credentials()
        page.fill("input[type=text] >> nth=0", account)
        page.fill("input[type=password]", password)
        # 找验证码图片：取页面所有img，挑尺寸像验证码的
        imgs = page.locator("img")
        cap_img = None
        for i in range(imgs.count()):
            box = imgs.nth(i).bounding_box()
            if box and 60 < box["width"] < 200 and 20 < box["height"] < 80:
                cap_img = imgs.nth(i)
                break
        if cap_img is None:
            cap_img = imgs.last
        png = cap_img.screenshot()
        (OUT / "captcha.png").write_bytes(png)
        code = ocr.classification(png)
        print("OCR captcha =>", repr(code))
        page.fill("input[type=text] >> nth=1", code)  # 第2个text是验证码框
        page.click("button:has-text('登')")
        page.wait_for_timeout(3500)
        logged_in = page.locator("input[type=password]").count() == 0

    page.wait_for_timeout(2000)
    page.screenshot(path=str(OUT / "after_login.png"), full_page=False)
    print("LOGGED_IN =", logged_in, "URL =", page.url)
    ctx.close()
