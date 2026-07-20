"""Single real-send verification protected by an explicit double confirmation."""
import os
import sys

from dotenv import load_dotenv

from core.config_loader import load_config
from core.browser import BrowserSession
from core.message_reader import MessageReader
from core import risk as risk_mod, ai_reply, sender


def allow_smoke_send(argv):
    """Allow a real send only when both independent confirmations are present."""
    return "--confirm-send" in argv and os.getenv("ALLOW_SMOKE_SEND") == "YES"


def main(argv=None):
    load_dotenv()
    argv = sys.argv[1:] if argv is None else argv
    if not allow_smoke_send(argv):
        print("Refusing to send. Use --confirm-send and set ALLOW_SMOKE_SEND=YES.")
        return 2

    cfg = load_config("config.yaml")
    cfg["send"]["auto_send"] = True
    cfg["send"]["max_sends_per_run"] = 1

    session = BrowserSession(cfg).start()
    try:
        assert session.login(), "Login failed"
        session.open_console()
        reader = MessageReader(session.page, cfg)
        assert reader.select_shop(cfg["target"]["shop"]), "Shop selection failed"
        reader.switch_tab(cfg["target"]["tab"])
        conversation_ids = reader.list_conversation_ids()
        print("conv ids:", conversation_ids)
        sent_done = False
        for conversation_id in conversation_ids:
            reader.open_conversation_by_id(conversation_id)
            message = reader.read_last_customer_message()
            if not message:
                continue
            text = message["original"]
            hit, _ = risk_mod.detect_risk(text, cfg["risk_keywords"])
            intent = ai_reply.classify_intent(text)
            print(f"cid={conversation_id} intent={intent} risk={hit} msg={text[:40]!r}")
            if sender.should_auto_send(hit, intent, cfg):
                order = reader.read_order()
                language = ai_reply.pick_reply_language(text, cfg)
                reply = ai_reply.generate_reply(text, order, language, intent, cfg["deepseek"])
                reader.fill_reply(reply)
                result = sender.send_reply(session.page, cfg, reply)
                print("SEND RESULT:", result, "| reply:", reply[:60])
                sent_done = True
                break
        if not sent_done:
            print("No eligible high-confidence, non-risk conversation was sent.")
        print("SMOKE SEND DONE")
        return 0
    finally:
        session.close()


if __name__ == "__main__":
    raise SystemExit(main())
