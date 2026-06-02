import time
import traceback

from core import risk as risk_mod
from core import ai_reply
from core import sender as sender_mod


def list_unread_stores(page, cfg: dict) -> list[str]:
    """返回需要处理的店铺名列表。only_red_dot_stores=True 时按红点过滤; 否则返回全部。"""
    sel = cfg["selectors"]
    items = page.locator(sel["shop_list_item"])
    n = items.count()
    all_names = []
    for i in range(n):
        try:
            all_names.append(items.nth(i).inner_text().strip())
        except Exception:
            pass
    if not cfg["loop"]["only_red_dot_stores"]:
        return all_names

    red = []
    for i in range(n):
        li = items.nth(i)
        try:
            name = li.inner_text().strip()
            has_dot = li.evaluate(
                """el => {
                    const sp = el.querySelector('span');
                    if (!sp) return false;
                    const bg = getComputedStyle(sp).backgroundColor || '';
                    const m = bg.match(/rgba?\\(([^)]+)\\)/);
                    if (!m) return false;
                    const p = m[1].split(',').map(x => parseFloat(x));
                    const a = p.length === 4 ? p[3] : 1;
                    return a > 0 && !(p[0] > 240 && p[1] > 240 && p[2] > 240);
                }"""
            )
        except Exception:
            has_dot = False
        if has_dot:
            red.append(name)
    return red if red else all_names


def _new_record(shop, conversation_id=None):
    return {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "shop": shop,
            "conversation_id": conversation_id, "customer_msg": None, "order_id": None,
            "status": None, "logistics": None, "ai_reply": None,
            "risk": False, "state": "init", "sent": False}


def process_all(session, reader, cfg, log_fn) -> dict:
    """遍历店铺->每店全部未读会话: 读->风控->生成->填充->(放行则)发送->日志。"""
    page = session.page
    sent_count = 0
    processed = set()
    stores = list_unread_stores(page, cfg)
    for shop in stores:
        try:
            if not reader.select_shop(shop):
                continue
            reader.switch_tab(cfg["target"]["tab"])
            for cid in reader.list_conversation_ids():
                if cid in processed:
                    continue
                processed.add(cid)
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

                    lang = ai_reply.detect_language(text)
                    intent = ai_reply.classify_intent(text)
                    reply = ai_reply.generate_reply(text, order, lang, intent, cfg["deepseek"])
                    rec["ai_reply"] = reply
                    reader.fill_reply(reply)

                    if sender_mod.should_auto_send(False, intent, cfg):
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
                except Exception:
                    rec["state"] = "异常:" + traceback.format_exc().splitlines()[-1]
                    session.screenshot("conv_exception")
                    log_fn(rec)
                    continue
        except Exception:
            session.screenshot("store_exception")
            continue
    return {"stores": len(stores), "processed": len(processed), "sent": sent_count}
