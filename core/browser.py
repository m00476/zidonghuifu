import time
from pathlib import Path
from playwright.sync_api import sync_playwright, Page, TimeoutError as PWTimeout
import ddddocr

from core.config_loader import resolve_account_credentials
from core.shop_unread import parse_shop_unread, rewrite_size


class BrowserSession:
    def __init__(self, config: dict):
        self.cfg = config
        self.ocr = ddddocr.DdddOcr(show_ad=False)
        self._pw = None
        self.ctx = None
        self.page: Page | None = None
        self.shop_unread: dict = {}   # {店铺名: 未读数}, open_console 时从 shoplist 接口捕获

    def start(self):
        b = self.cfg["browser"]
        self._pw = sync_playwright().start()
        self.ctx = self._pw.chromium.launch_persistent_context(
            b["user_data_dir"], headless=b["headless"],
            viewport={"width": b["viewport_width"], "height": b["viewport_height"]},
        )
        self.ctx.set_default_timeout(b["default_timeout_ms"])
        self.page = self.ctx.pages[0] if self.ctx.pages else self.ctx.new_page()
        self.page.route("**/conversations/shoplist*", self._shoplist_route)
        return self

    def _shoplist_route(self, route):
        req = route.request
        try:
            if "conversations/shoplist" in req.url and "shop_name=" not in req.url:
                route.continue_(url=rewrite_size(req.url, self.cfg["loop"]["shop_page_size"]))
                return
        except Exception:
            pass
        route.continue_()

    def _needs_login(self) -> bool:
        return self.page.locator(self.cfg["selectors"]["login_password"]).count() > 0

    def _solve_captcha(self) -> str:
        c = self.cfg["login"]["captcha_img"]
        imgs = self.page.locator("img")
        cap = imgs.last
        for i in range(imgs.count()):
            box = imgs.nth(i).bounding_box()
            if box and c["min_w"] < box["width"] < c["max_w"] and c["min_h"] < box["height"] < c["max_h"]:
                cap = imgs.nth(i)
                break
        return self.ocr.classification(cap.screenshot())

    def login(self):
        sel = self.cfg["selectors"]
        username, password = resolve_account_credentials(self.cfg)
        self.page.goto(self.cfg["site"]["login_url"], wait_until="networkidle")
        self.page.wait_for_timeout(1500)
        for attempt in range(self.cfg["login"]["max_retries"]):
            if not self._needs_login():
                return True
            self.page.fill(sel["login_username"], username)
            self.page.fill(sel["login_password"], password)
            self.page.fill(sel["login_captcha"], self._solve_captcha())
            self.page.click(sel["login_button"])
            self.page.wait_for_timeout(3000)
        return not self._needs_login()

    def open_console(self):
        # 捕获 shoplist 接口响应, 提取每店未读数(界面红点是统一装饰, 不可用)
        self.shop_unread = {}

        def _capture(resp):
            if "conversations/shoplist" in resp.url:
                try:
                    self.shop_unread.update(parse_shop_unread(resp.json()))
                except Exception:
                    pass

        self.page.on("response", _capture)
        try:
            self.page.goto(self.cfg["site"]["console_url"], wait_until="networkidle")
            self.page.wait_for_selector(self.cfg["selectors"]["shop_list_item"], timeout=20000)
            self.page.wait_for_timeout(1500)
        finally:
            try:
                self.page.remove_listener("response", _capture)
            except Exception:
                pass

    def screenshot(self, tag: str) -> str:
        ts = time.strftime("%Y%m%d_%H%M%S")
        path = f"screenshots/{ts}_{tag}.png"
        Path("screenshots").mkdir(exist_ok=True)
        try:
            self.page.screenshot(path=path)
        except Exception:
            pass
        return path

    def close(self):
        if self.ctx:
            self.ctx.close()
        if self._pw:
            self._pw.stop()
