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

    # (1) 红点检测: 打印筛出的店铺数(全量, 不触发 DeepSeek)
    stores = nav.list_unread_stores(s.page, cfg)
    total = s.page.locator(cfg["selectors"]["shop_list_item"]).count()
    print(f"RED-DOT STORES: {len(stores)} / {total} total -> {stores[:12]}")

    # (2) 仅取第 1 个店铺验证循环闭环, 避免对全部店铺大量调用 DeepSeek
    nav.list_unread_stores = lambda page, c: stores[:1]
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
