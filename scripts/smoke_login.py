from core.config_loader import load_config
from core.browser import BrowserSession

cfg = load_config("config.yaml")
s = BrowserSession(cfg).start()
try:
    ok = s.login()
    print("login ok =", ok)
    s.open_console()
    n = s.page.locator(cfg["selectors"]["shop_list_item"]).count()
    print("shop count =", n)
    s.screenshot("smoke_console")
    assert ok and n > 0, "登录或店铺加载失败"
    print("SMOKE PASS")
finally:
    s.close()
