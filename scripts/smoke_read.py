from core.config_loader import load_config
from core.browser import BrowserSession
from core.message_reader import MessageReader

cfg = load_config("config.yaml")
s = BrowserSession(cfg).start()
try:
    assert s.login(), "登录失败"
    s.open_console()
    r = MessageReader(s.page, cfg)
    assert r.select_shop(cfg["target"]["shop"]), "选店铺失败"
    r.switch_tab(cfg["target"]["tab"])
    conv = r.open_first_conversation()
    print("conversation:", conv)
    msg = r.read_last_customer_message()
    print("last customer msg:", (msg or {}).get("original"))
    order = r.read_order()
    print("order_id:", order.get("order_id"), "status:", order.get("status"))
    s.screenshot("smoke_read")
    assert conv and msg and order.get("order_id"), "读取不完整"
    print("SMOKE READ PASS")
finally:
    s.close()
