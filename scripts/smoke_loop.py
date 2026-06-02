from dotenv import load_dotenv

import core.store_navigator as nav
from core.config_loader import load_config
from core.browser import BrowserSession
from core.message_reader import MessageReader

load_dotenv()   # 注入 .env 中的 DEEPSEEK_API_KEY, 使 dry-run 也走真实生成填充
cfg = load_config("config.yaml")
cfg["send"]["auto_send"] = False        # 强制 dry-run
cfg["loop"]["max_stores_per_run"] = 2   # 冒烟用小上限
cfg["loop"]["max_convs_per_run"] = 5

s = BrowserSession(cfg).start()
records = []
try:
    assert s.login(), "登录失败"
    s.open_console()
    reader = MessageReader(s.page, cfg)

    # (1) 全量加载: DOM 应渲染远多于50个店铺; shop_unread 含全部
    total_li = s.page.locator(cfg["selectors"]["shop_list_item"]).count()
    stores = nav.list_unread_stores(s, cfg)
    print(f"DOM li={total_li}, mapped unread stores={len(s.shop_unread)}, unread>0={len(stores)}")
    print("unread head:", stores[:8])
    assert total_li > 50, "路由改写未生效, DOM 仍只有<=50店"
    assert len(stores) > 0

    # (2) 跑循环, 验证上限生效(<=2店, <=5会话, dry-run不发送)
    summary = nav.process_all(s, reader, cfg, lambda r: records.append(r))
    print("SUMMARY:", summary)
    assert summary["stores"] <= 2, "超出 max_stores_per_run"
    assert summary["convs"] <= 5, "超出 max_convs_per_run"
    assert summary["sent"] == 0, "dry-run 不应发送"
    print("SMOKE LOOP PASS")
finally:
    s.close()
