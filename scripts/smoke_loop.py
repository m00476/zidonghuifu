from dotenv import load_dotenv

import core.store_navigator as nav
from core.config_loader import load_config
from core.browser import BrowserSession
from core.message_reader import MessageReader

load_dotenv()   # 注入 .env 中的 DEEPSEEK_API_KEY, 使 dry-run 也走真实生成填充
cfg = load_config("config.yaml")
cfg["send"]["auto_send"] = False   # 强制 dry-run

s = BrowserSession(cfg).start()
records = []
try:
    assert s.login(), "登录失败"
    s.open_console()
    reader = MessageReader(s.page, cfg)

    # (1) 未读筛选(基于 shoplist 接口 unread 字段): 打印筛出的店铺数(不触发 DeepSeek)
    stores = nav.list_unread_stores(s, cfg)
    total = s.page.locator(cfg["selectors"]["shop_list_item"]).count()
    print(f"UNREAD STORES: {len(stores)} / {total} visible -> {stores[:12]}")
    print("UNREAD MAP sample:", dict(list(s.shop_unread.items())[:5]), "... total mapped:", len(s.shop_unread))

    # (2) 仅取第 1 个店铺验证循环闭环, 避免对全部店铺大量调用 DeepSeek
    nav.list_unread_stores = lambda sess, c: stores[:1]
    summary = nav.process_all(s, reader, cfg, lambda r: records.append(r))
    print("SUMMARY:", summary)
    states = {}
    for r in records:
        states[r["state"]] = states.get(r["state"], 0) + 1
    print("STATE COUNTS:", states)
    assert summary["sent"] == 0, "dry-run 不应发送"
    print("SMOKE LOOP PASS")
finally:
    s.close()
