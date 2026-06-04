import time
import traceback

from playwright.sync_api import Error as PWError
from core import risk as risk_mod
from core import ai_reply
from core import sender as sender_mod

def _is_browser_closed(exc: Exception) -> bool:
    """判断异常是否因浏览器/页面已关闭, 此时应停止整个循环。"""
    msg = str(exc).lower()
    return "target page" in msg or "target closed" in msg or "browser has been closed" in msg


def list_unread_stores(session, cfg: dict) -> list[str]:
    """返回需要处理的店铺名列表。

    only_red_dot_stores=True 时, 用 shoplist 接口的 unread 字段(session.shop_unread)
    筛出可见且 unread>0 的店铺, 并按未读数降序(未读多的优先); 否则返回全部可见店铺。
    接口未捕获到未读数时, 兜底返回全部可见店铺(全遍历, 空 Unread 的店自然跳过)。
    """
    page = session.page
    sel = cfg["selectors"]
    items = page.locator(sel["shop_list_item"])
    n = items.count()
    visible = []
    for i in range(n):
        try:
            visible.append(items.nth(i).inner_text().strip())
        except Exception:
            pass

    if not cfg["loop"]["only_red_dot_stores"]:
        return visible

    unread_map = getattr(session, "shop_unread", {}) or {}
    if not unread_map:
        return visible  # 兜底: 未拿到接口未读数则全遍历

    filtered = [(name, unread_map.get(name, 0)) for name in visible
                if unread_map.get(name, 0) > 0]
    filtered.sort(key=lambda x: x[1], reverse=True)
    return [name for name, _ in filtered]


def _new_record(shop, conversation_id=None):
    return {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "shop": shop,
            "conversation_id": conversation_id, "customer_msg": None, "order_id": None,
            "status": None, "logistics": None, "ai_reply": None,
            "risk": False, "state": "init", "sent": False}


def process_all(session, reader, cfg, log_fn) -> dict:
    """遍历未读店铺->每店全部未读会话: 读->风控->生成->填充->(放行则)发送->日志。
    受 loop.max_stores_per_run / loop.max_convs_per_run 单轮上限约束。"""
    page = session.page
    loop_cfg = cfg["loop"]
    max_stores = loop_cfg.get("max_stores_per_run", 0)
    max_convs = loop_cfg.get("max_convs_per_run", 0)
    sent_count = 0
    conv_count = 0
    processed = set()
    stores = list_unread_stores(session, cfg)
    if max_stores:
        stores = stores[:max_stores]
    tabs = cfg["target"].get("tabs") or [cfg["target"].get("tab", "Unread")]
    for shop in stores:
        try:
            if not reader.select_shop(shop):
                continue
            for tab in tabs:
                reader.switch_tab(tab)
                for cid in reader.list_conversation_ids():
                    if max_convs and conv_count >= max_convs:
                        break
                    if cid in processed:
                        continue
                    processed.add(cid)
                    conv_count += 1
                    rec = _new_record(shop, cid)
                    try:
                        if not reader.open_conversation_by_id(cid):
                            rec["state"] = "异常:会话未找到"
                            log_fn(rec); continue
                        msg = reader.read_last_customer_message()
                        if not msg:
                            rec["state"] = "异常:未读到客户消息"
                            session.screenshot("no_message"); log_fn(rec); continue
                        text = msg["original"]
                        rec["customer_msg"] = text
                        order = reader.read_order()
                        rec["order_id"] = order.get("order_id")
                        rec["status"] = order.get("status")
                        rec["logistics"] = order.get("logistics")

                        hit, matched = risk_mod.detect_risk(text, cfg["risk_keywords"])
                        if hit:
                            rec["risk"] = True
                            rec["state"] = f"需要人工处理(命中:{','.join(matched)})"
                            session.screenshot("risk_manual"); log_fn(rec); continue

                        if ai_reply.is_closing_message(text, cfg):
                            reply = cfg["closing_reply"]
                            intent = "closing"
                        elif ai_reply.is_product_inquiry(text, cfg):
                            product_reply = ai_reply.make_product_reply(order)
                            if product_reply:
                                reply = product_reply
                                intent = "product_inquiry"
                            else:
                                lang = ai_reply.pick_reply_language(text, cfg)
                                intent = ai_reply.classify_intent(text)
                                reply = ai_reply.generate_reply(text, order, lang, intent, cfg["deepseek"])
                        else:
                            lang = ai_reply.pick_reply_language(text, cfg)
                            intent = ai_reply.classify_intent(text)
                            reply = ai_reply.generate_reply(text, order, lang, intent, cfg["deepseek"])
                        rec["ai_reply"] = reply
                        reader.fill_reply(reply)

                        # unreply 标签只填不发(已读未回复，人工确认后再发)
                        if tab != "unreply" and sender_mod.should_auto_send(False, intent, cfg):
                            if sent_count < cfg["send"]["max_sends_per_run"]:
                                res = sender_mod.send_reply(page, cfg, reply)
                                if res["sent"] and res["verified"]:
                                    sent_count += 1
                                    rec["sent"] = True
                                    rec["state"] = "已发送"
                                else:
                                    rec["state"] = "发送失败:" + (res["error"] or "")
                                    session.screenshot("send_failed")
                            else:
                                rec["state"] = "达发送上限-仅填充"
                        else:
                            rec["state"] = "已填充待人工确认"
                        log_fn(rec)
                    except Exception as e:
                        rec["state"] = "异常:" + traceback.format_exc().splitlines()[-1]
                        log_fn(rec)
                        if _is_browser_closed(e):
                            raise
                        try:
                            session.screenshot("conv_exception")
                        except Exception:
                            pass
                        continue
                if max_convs and conv_count >= max_convs:
                    break
        except Exception as e:
            try:
                session.screenshot("store_exception")
            except Exception:
                pass
            if _is_browser_closed(e):
                break
    return {"stores": len(stores), "processed": len(processed),
            "sent": sent_count, "convs": conv_count}
