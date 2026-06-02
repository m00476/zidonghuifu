"""抓 500: 进控制台->选店->切 All/Unread/unreply, 记录所有 >=400 响应。"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
from core.config_loader import load_config
from core.browser import BrowserSession
from core.message_reader import MessageReader

cfg = load_config(str(Path(__file__).parent.parent / "config.yaml"))
errors = []

s = BrowserSession(cfg).start()
try:
    s.page.on("response", lambda r: errors.append((r.status, r.url)) if r.status >= 400 else None)
    assert s.login(), "登录失败"
    s.open_console()
    r = MessageReader(s.page, cfg)
    # 选第一个未读店
    import core.store_navigator as nav
    stores = nav.list_unread_stores(s, cfg)
    print("第一个未读店:", stores[0] if stores else None)
    r.select_shop(stores[0])
    for tab in ["All", "Unread", "unreply"]:
        errors.clear()
        ok = r.switch_tab(tab)
        s.page.wait_for_timeout(2500)
        print(f"切到 {tab} (found={ok}): >=400响应 = {errors}")
    s.page.wait_for_timeout(1000)
finally:
    s.close()
