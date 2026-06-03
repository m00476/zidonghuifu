import sys
import time
import traceback
from dotenv import load_dotenv

from core.config_loader import load_config
from core.browser import BrowserSession
from core.message_reader import MessageReader
from core import risk as risk_mod
from core import ai_reply
from core.logger import log_record
from core import store_navigator

LOG_XLSX = "data/logs.xlsx"


def run_single():
    load_dotenv()
    cfg = load_config("config.yaml")
    session = BrowserSession(cfg).start()
    record = {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "shop": cfg["target"]["shop"],
              "conversation_id": None, "customer_msg": None, "order_id": None,
              "status": None, "logistics": None, "ai_reply": None,
              "risk": False, "state": "init", "sent": False}
    try:
        if not session.login():
            record["state"] = "异常:登录失败"
            session.screenshot("login_failed")
            return _finish(record)
        session.open_console()
        reader = MessageReader(session.page, cfg)

        if not reader.select_shop(cfg["target"]["shop"]):
            record["state"] = "异常:店铺未找到"
            session.screenshot("shop_not_found")
            return _finish(record)
        reader.switch_tab(cfg["target"]["tab"])

        conv = reader.open_first_conversation()
        if not conv:
            record["state"] = "无未读会话"
            return _finish(record)
        record["conversation_id"] = conv["conversation_id"]

        msg = reader.read_last_customer_message()
        if not msg:
            record["state"] = "异常:未读到客户消息"
            session.screenshot("no_message")
            return _finish(record)
        customer_text = msg["original"]
        record["customer_msg"] = customer_text

        order = reader.read_order()
        record["order_id"] = order.get("order_id")
        record["status"] = order.get("status")
        record["logistics"] = order.get("logistics")

        hit, matched = risk_mod.detect_risk(customer_text, cfg["risk_keywords"])
        if hit:
            record["risk"] = True
            record["state"] = f"需要人工处理(命中:{','.join(matched)})"
            session.screenshot("risk_manual")
            return _finish(record)

        if ai_reply.is_closing_message(customer_text, cfg):
            reply = cfg["closing_reply"]
            intent = "closing"
        elif ai_reply.is_product_inquiry(customer_text, cfg):
            product_reply = ai_reply.make_product_reply(order)
            if product_reply:
                reply = product_reply
                intent = "product_inquiry"
            else:
                lang = ai_reply.pick_reply_language(customer_text, cfg)
                intent = ai_reply.classify_intent(customer_text)
                reply = ai_reply.generate_reply(customer_text, order, lang, intent, cfg["deepseek"])
        else:
            lang = ai_reply.pick_reply_language(customer_text, cfg)
            intent = ai_reply.classify_intent(customer_text)
            reply = ai_reply.generate_reply(customer_text, order, lang, intent, cfg["deepseek"])
        record["ai_reply"] = reply

        reader.fill_reply(reply)
        record["state"] = "已填充待人工确认"
        session.screenshot("reply_filled")
        return _finish(record)
    except Exception:
        record["state"] = "异常:" + traceback.format_exc().splitlines()[-1]
        session.screenshot("exception")
        traceback.print_exc()
        return _finish(record)
    finally:
        try:
            if sys.stdin.isatty():
                input("处理完成，回车关闭浏览器...")
        except EOFError:
            pass
        session.close()


def _finish(record):
    log_record(LOG_XLSX, record)
    print("RESULT:", record["state"], "| reply:", (record["ai_reply"] or "")[:60])
    return record


def run_loop():
    load_dotenv()
    cfg = load_config("config.yaml")
    session = BrowserSession(cfg).start()
    try:
        if not session.login():
            print("RESULT: 异常:登录失败")
            session.screenshot("login_failed")
            return
        session.open_console()
        reader = MessageReader(session.page, cfg)
        summary = store_navigator.process_all(
            session, reader, cfg, lambda r: log_record(LOG_XLSX, r)
        )
        print("LOOP DONE:", summary)
        return summary
    except Exception:
        traceback.print_exc()
        session.screenshot("loop_exception")
    finally:
        try:
            if sys.stdin.isatty():
                input("处理完成，回车关闭浏览器...")
        except EOFError:
            pass
        session.close()


if __name__ == "__main__":
    run_loop()
