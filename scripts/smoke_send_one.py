"""单条真实发送验证: auto_send 开、上限1, 选首个高置信非风险会话真发1条。"""
from dotenv import load_dotenv

from core.config_loader import load_config
from core.browser import BrowserSession
from core.message_reader import MessageReader
from core import risk as risk_mod, ai_reply, sender

load_dotenv()
cfg = load_config("config.yaml")
cfg["send"]["auto_send"] = True
cfg["send"]["max_sends_per_run"] = 1

s = BrowserSession(cfg).start()
try:
    assert s.login(), "登录失败"
    s.open_console()
    r = MessageReader(s.page, cfg)
    assert r.select_shop(cfg["target"]["shop"]), "选店铺失败"
    r.switch_tab(cfg["target"]["tab"])
    ids = r.list_conversation_ids()
    print("conv ids:", ids)
    sent_done = False
    for cid in ids:
        r.open_conversation_by_id(cid)
        msg = r.read_last_customer_message()
        if not msg:
            continue
        text = msg["original"]
        hit, _ = risk_mod.detect_risk(text, cfg["risk_keywords"])
        intent = ai_reply.classify_intent(text)
        print(f"cid={cid} intent={intent} risk={hit} msg={text[:40]!r}")
        if sender.should_auto_send(hit, intent, cfg):
            order = r.read_order()
            lang = ai_reply.pick_reply_language(text, cfg)
            reply = ai_reply.generate_reply(text, order, lang, intent, cfg["deepseek"])
            r.fill_reply(reply)
            res = sender.send_reply(s.page, cfg, reply)
            print("SEND RESULT:", res, "| reply:", reply[:60])
            sent_done = True
            break
    if not sent_done:
        print("没有符合放行条件的高置信会话可发(全部为other/风险)，未发送。")
    print("SMOKE SEND DONE")
finally:
    s.close()
