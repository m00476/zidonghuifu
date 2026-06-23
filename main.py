import sys
import time
import traceback
from dotenv import load_dotenv

from core.config_loader import load_config
from core.browser import BrowserSession
from core.message_reader import MessageReader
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

        # 与 run_loop 共用同一套决策逻辑(取消订单/错发漏发/产品跳过/物流轨迹)
        intent, reply = store_navigator._determine_reply(customer_text, order, cfg, reader)

        if intent == "skip":
            record["state"] = "跳过:产品规格咨询"
            return _finish(record)
        if intent == "risk":
            record["risk"] = True
            record["state"] = f"需要人工处理(命中:{reply})"
            session.screenshot("risk_manual")
            return _finish(record)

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
        _auto_report(summary)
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


def run_loop_api():
    """API 版多店铺循环(脱离浏览器): 无头登录拿 token -> ErpApi 收发。
    判断逻辑与 run_loop 完全一致, 但不爬 DOM、不点按钮。"""
    from urllib.parse import urlparse
    from core import erp_api
    from core.config_loader import resolve_account_credentials

    load_dotenv()
    cfg = load_config("config.yaml")
    user, pw = resolve_account_credentials(cfg)
    p = urlparse(cfg["site"]["login_url"])
    site = f"{p.scheme}://{p.netloc}"
    token = erp_api.login(site, user, pw)
    api = erp_api.ErpApi(f"{site}/shopeeApi/ozon", token, user)
    summary = store_navigator.process_all_api(
        api, cfg, lambda r: log_record(LOG_XLSX, r)
    )
    print("LOOP DONE(API):", summary)
    _auto_report(summary)
    return summary


def _auto_report(summary):
    """运行结束自动生成带中文翻译的报告(失败不影响主流程)。"""
    try:
        from core.report import generate_report
        n = max(int(summary.get("convs", 0)) if summary else 0, 50)
        out = generate_report(n=n)
        if out:
            print(f"报告已生成: {out}")
    except Exception as e:
        print(f"(报告生成跳过: {e})")


if __name__ == "__main__":
    import sys as _sys
    if "--api" in _sys.argv:
        run_loop_api()
    else:
        run_loop()
