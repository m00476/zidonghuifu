import sys
import time
import traceback
from pathlib import Path
from urllib.parse import urlparse
from dotenv import load_dotenv

from core.config_loader import load_config
from core.run_lock import RunLock
from core.browser import BrowserSession
from core.message_reader import MessageReader
from core.logger import log_last_row, log_record, log_records
from core.run_report import write_run_report
from core.run_history import archive_run_report
from core import store_navigator
from core import sender as sender_mod

LOG_XLSX = "data/logs.xlsx"
RUN_DAILY_REPORT = "data/运行日报.md"
RUN_HISTORY_DIR = "data/run_history"


def validate_agent_runtime(cfg, argv=None):
    agent = cfg.get("agent") if type(cfg) is dict else None
    if type(agent) is not dict or agent.get("enabled") is not True:
        return

    send = cfg.get("send")
    if type(send) is not dict or send.get("auto_send") is not False:
        raise RuntimeError("Agent 模式要求 send.auto_send 必须为 false。")
    if "--api" in (argv or []):
        raise RuntimeError("启用 Agent 时不能使用 --api；Agent 仅支持浏览器人工审核。")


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


def run_loop(cfg):
    load_dotenv()
    records = []
    start_row = log_last_row(LOG_XLSX) + 1
    summary = None
    report_result = None
    status = "异常"
    started_at = time.strftime("%Y-%m-%d %H:%M:%S")
    session = BrowserSession(cfg).start()
    try:
        if not session.login():
            print("RESULT: 异常:登录失败")
            session.screenshot("login_failed")
            return
        session.open_console()
        reader = MessageReader(session.page, cfg)
        summary = store_navigator.process_all(session, reader, cfg, records.append)
        print("LOOP DONE:", summary)
        status = "完成"
        return summary
    except Exception:
        traceback.print_exc()
        session.screenshot("loop_exception")
    finally:
        try:
            try:
                log_records(LOG_XLSX, records)
            except Exception as e:
                status = "异常"
                print(f"ERROR: batch log flush failed: {e}")
                raise
            report_result = _auto_report(summary, start_row)
        finally:
            _write_daily_report(
                status=status,
                mode="browser",
                started_at=started_at,
                summary=summary,
                report_result=report_result,
                shadow_evidence=_is_shadow_runtime(cfg, "browser"),
            )
            try:
                if sys.stdin.isatty():
                    input("处理完成，回车关闭浏览器...")
            except EOFError:
                pass
            session.close()


def run_loop_api(cfg):
    """API 版多店铺循环(脱离浏览器): 无头登录拿 token -> ErpApi 收发。
    判断逻辑与 run_loop 完全一致, 但不爬 DOM、不点按钮。"""
    from urllib.parse import urlparse
    from core import erp_api
    from core.config_loader import resolve_account_credentials

    load_dotenv()
    records = []
    start_row = log_last_row(LOG_XLSX) + 1
    summary = None
    report_result = None
    status = "异常"
    started_at = time.strftime("%Y-%m-%d %H:%M:%S")
    try:
        user, pw = resolve_account_credentials(cfg)
        p = urlparse(cfg["site"]["login_url"])
        site = f"{p.scheme}://{p.netloc}"
        token = erp_api.login(site, user, pw)
        api = erp_api.ErpApi(f"{site}/shopeeApi/ozon", token, user)
        summary = store_navigator.process_all_api(api, cfg, records.append)
        print("LOOP DONE(API):", summary)
        status = "完成"
        return summary
    finally:
        try:
            try:
                log_records(LOG_XLSX, records)
            except Exception as e:
                status = "异常"
                print(f"ERROR: batch log flush failed: {e}")
                raise
            report_result = _auto_report(summary, start_row)
        finally:
            _write_daily_report(
                status=status,
                mode="api",
                started_at=started_at,
                summary=summary,
                report_result=report_result,
                shadow_evidence=False,
            )


def _auto_report(summary, start_row):
    """运行结束自动生成带中文翻译的报告(失败不影响主流程)。"""
    try:
        from core.report import generate_report
        result = generate_report(start_row=start_row)
        print(
            "报告结果: "
            f"path={result['path']}, "
            f"rows={result['rows']}, "
            f"translated={result['translated']}, "
            f"translation_failures={result['translation_failures']}"
        )
        for error in result["errors"]:
            print(f"报告错误: {error}")
        return result
    except Exception as e:
        print(f"(报告生成跳过: {e})")


def _is_shadow_runtime(cfg, mode):
    """Return whether this browser run is provably in the safe shadow state."""
    agent = cfg.get("agent") if isinstance(cfg, dict) else None
    send = cfg.get("send") if isinstance(cfg, dict) else None
    return (
        mode == "browser"
        and isinstance(agent, dict)
        and agent.get("enabled") is True
        and agent.get("mode") == "shadow"
        and isinstance(send, dict)
        and send.get("auto_send") is False
    )


def _write_daily_report(*, status, mode, started_at, summary, report_result,
                        shadow_evidence=False):
    """Best-effort local daily report that cannot replace the original failure."""
    ended_at = time.strftime("%Y-%m-%d %H:%M:%S")
    try:
        write_run_report(
            RUN_DAILY_REPORT,
            status=status,
            mode=mode,
            started_at=started_at,
            ended_at=ended_at,
            summary=summary,
            report_result=report_result,
            shadow_evidence=shadow_evidence,
        )
    except Exception as e:
        print(f"(日报生成跳过: {e})")
        return

    try:
        archive_run_report(RUN_DAILY_REPORT, RUN_HISTORY_DIR, ended_at)
    except Exception as e:
        print(f"(历史日报归档跳过: {e})")


def select_run_mode(argv, cfg):
    validate_agent_runtime(cfg, argv)
    auto_send = sender_mod.require_auto_send_bool(cfg)
    has_api = "--api" in argv
    has_browser = "--browser" in argv
    if has_api and has_browser:
        raise RuntimeError("不能同时指定 --api 和 --browser。")
    if has_api:
        return "api"
    if has_browser:
        return "browser"
    return "api" if auto_send else "browser"


def _warn_for_http_url(cfg):
    login_url = cfg.get("site", {}).get("login_url", "")
    if urlparse(login_url).scheme.lower() == "http":
        print("警告：ERP 使用 HTTP 连接，请仅在受信任网络或 VPN 中运行。")


def main(argv=None):
    cfg = load_config("config.yaml")
    args = sys.argv[1:] if argv is None else argv
    validate_agent_runtime(cfg, args)
    mode = select_run_mode(args, cfg)
    _warn_for_http_url(cfg)
    with RunLock(Path("data") / ".run.lock"):
        if mode == "api":
            return run_loop_api(cfg)
        return run_loop(cfg)


if __name__ == "__main__":
    main()
