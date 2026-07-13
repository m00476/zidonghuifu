import time
import traceback

from playwright.sync_api import Error as PWError
from core import risk as risk_mod
from core import ai_reply
from core import order_reader
from core import sender as sender_mod
from core.agent_assistant import AgentAssistant, AgentRunResult
from core.agent_client import AgentClient
from core.agent_tools import AgentTools
from core.message_parser import extract_last_customer_message

# UI 标签名 -> 接口 find_type
_TAB_FIND_TYPE = {"Unread": "unread", "unreply": "unreply", "All": "all"}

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
            "risk": False, "state": "init", "sent": False,
            "agent_intent": None, "agent_confidence": None, "agent_reply": None,
            "agent_action": None, "agent_error_category": None,
            "agent_tools": "", "agent_latency_ms": None}


_LOGISTICS_INTENTS = {"logistics", "not_received"}


def _agent_enabled(cfg: dict) -> bool:
    agent = cfg.get("agent") if type(cfg) is dict else None
    return type(agent) is dict and agent.get("enabled") is True


def _run_agent(text: str, order: dict, cfg: dict, reader):
    """Run the read-only Agent through one replaceable browser-only helper."""
    try:
        tools = AgentTools(
            [{"role": "customer", "text": text}],
            order,
            tracking_reader=reader.read_logistics_detail,
        )
        client = AgentClient(cfg["deepseek"])
        return AgentAssistant(client, cfg).decide(text, tools)
    except Exception:
        return AgentRunResult(None, (), 0, "client_error", False)


def _record_agent_result(rec: dict, result) -> None:
    decision = getattr(result, "decision", None)
    rec["agent_intent"] = getattr(decision, "intent", None)
    rec["agent_confidence"] = getattr(decision, "confidence", None)
    rec["agent_reply"] = getattr(decision, "reply", None)
    rec["agent_action"] = getattr(decision, "action", None)
    rec["agent_error_category"] = getattr(result, "error_category", "client_error")
    tools_called = getattr(result, "tools_called", ())
    rec["agent_tools"] = ",".join(tool for tool in tools_called if type(tool) is str)
    rec["agent_latency_ms"] = getattr(result, "latency_ms", None)


def _determine_reply(text: str, order: dict, cfg: dict, reader=None,
                     return_expected_language: bool = False):
    """根据消息内容和订单数据决定意图和回复文本。
    返回 (intent, reply_text)；高风险时返回 ("risk", matched_keywords_str)。
    reader 不为 None 时，对物流类意图自动点开追踪链接补充轨迹信息。

    高风险先筛查，无需查询订单；非高风险多订单时按客户消息里的订单号选出对应订单，后续所有判断/回复都基于该订单，
    避免客户问新订单却回复了老订单的信息。
    """
    # 按客户消息中的订单号选出对应订单(多订单场景)；命中第几个订单也一并算出
    def result(intent: str, reply: str, expected_language: str | None = None):
        if return_expected_language:
            return intent, reply, expected_language
        return intent, reply

    hit, matched = risk_mod.detect_risk(text, cfg["risk_keywords"])
    if hit:
        return result("risk", ",".join(matched))

    orders = order.get("orders") or []
    # 多订单且客户未提供订单号 → 依赖具体订单的问题需反问订单号
    multi_no_id = len(orders) >= 2 and not order_reader.extract_order_ids(text)
    order = order_reader.select_order(order, text)
    order_index = 0
    if orders and order.get("order_id"):
        for i, o in enumerate(orders):
            if o.get("order_id") == order["order_id"]:
                order_index = i
                break

    if ai_reply.is_product_skip(text, cfg):
        return result("skip", "")

    # 以下几类与具体订单无关(通用回复)，多订单也无需反问
    if ai_reply.is_change_address_request(text, cfg):
        return result("change_address", cfg["change_address_reply"])

    if ai_reply.is_extend_pickup_request(text, cfg):
        return result("extend_pickup", cfg["extend_pickup_reply"])

    if ai_reply.is_wrong_product_complaint(text, cfg):
        return result("wrong_product", ai_reply.make_wrong_product_reply(cfg))

    # 取消订单依赖订单状态(已发货/未发货)：多订单未指明则先问订单号
    if ai_reply.is_cancel_request(text, cfg):
        if multi_no_id:
            return result("ask_order_id", cfg["ask_order_id_reply"])
        return result("cancel_order", ai_reply.make_cancel_reply(order, cfg))

    if ai_reply.is_closing_message(text, cfg):
        return result("closing", cfg["closing_reply"])

    # 商品咨询用对应订单的商品名：多订单未指明则先问订单号
    if ai_reply.is_product_inquiry(text, cfg):
        if multi_no_id:
            return result("ask_order_id", cfg["ask_order_id_reply"])
        product_reply = ai_reply.make_product_reply(order)
        if product_reply:
            return result("product_inquiry", product_reply)

    lang = ai_reply.pick_reply_language(text, cfg)
    intent = ai_reply.classify_intent(text)

    # 催促/问何时到达：固定时效安抚话术(不查轨迹、不调DeepSeek), 内容通用无需指明订单
    if intent == "urging":
        return result("urging", cfg["urging_reply"])

    # 物流类意图依赖具体订单：多订单未指明则先问订单号
    if intent in _LOGISTICS_INTENTS:
        if multi_no_id:
            return result("ask_order_id", cfg["ask_order_id_reply"])
        # 点开对应订单的追踪链接补充实时轨迹
        if reader is not None:
            tracking = reader.read_logistics_detail(order_index)
            if tracking:
                order["tracking_detail"] = tracking

    try:
        reply = ai_reply.generate_reply(text, order, lang, intent, cfg["deepseek"])
    except RuntimeError as exc:
        return result("ai_error", str(exc))
    return result(intent, reply, lang)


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
                while True:
                    if max_convs and conv_count >= max_convs:
                        break
                    # 每轮从实时列表取下一个未处理会话: 发送/已读会让会话移出列表并重排,
                    # 若用一次性快照再按ID回查, 发完头几个后剩余会大面积"会话未找到", 故每轮重读。
                    ids = reader.list_conversation_ids()
                    cid = next((c for c in ids if c not in processed), None)
                    if cid is None:
                        break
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

                        intent, reply, expected_language = _determine_reply(
                            text, order, cfg, reader, return_expected_language=True
                        )

                        if intent == "skip":
                            rec["state"] = "跳过:产品规格咨询"
                            log_fn(rec); continue

                        if intent == "risk":
                            rec["risk"] = True
                            rec["state"] = f"需要人工处理(命中:{reply})"
                            session.screenshot("risk_manual"); log_fn(rec); continue

                        if intent == "ai_error":
                            rec["risk"] = True
                            rec["state"] = f"需要人工处理(AI接口失败:{reply})"
                            session.screenshot("ai_error_manual"); log_fn(rec); continue

                        if _agent_enabled(cfg):
                            agent_cfg = cfg["agent"]
                            agent_result = _run_agent(text, order, cfg, reader)
                            _record_agent_result(rec, agent_result)

                            if agent_cfg.get("mode", "shadow") == "manual":
                                if agent_result.error_category:
                                    if agent_cfg.get("fallback_to_rules") is True:
                                        rec["ai_reply"] = reply
                                        reader.fill_reply(reply)
                                        rec["state"] = "Agent失败-已填充规则草稿"
                                    else:
                                        rec["state"] = "需要人工处理(Agent失败)"
                                elif agent_result.can_fill_draft:
                                    agent_reply = rec["agent_reply"]
                                    valid, reason = sender_mod.validate_reply(
                                        agent_reply, cfg, expected_language
                                    )
                                    if valid:
                                        rec["ai_reply"] = agent_reply
                                        reader.fill_reply(agent_reply)
                                        rec["state"] = "已填充待人工确认"
                                    else:
                                        rec["state"] = f"需要人工处理(Agent回复校验失败:{reason})"
                                else:
                                    rec["state"] = "需要人工处理(Agent草稿不可用)"
                                log_fn(rec); continue

                        rec["ai_reply"] = reply
                        auto_send = sender_mod.should_auto_send(False, intent, cfg)
                        if auto_send:
                            valid, reason = sender_mod.validate_reply(reply, cfg, expected_language)
                            if not valid:
                                rec["risk"] = True
                                rec["state"] = f"需要人工处理(回复校验失败:{reason})"
                                log_fn(rec); continue
                        reader.fill_reply(reply)

                        if auto_send:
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


# ===================== API 版(脱离浏览器) =====================

def _api_unread_stores(api, cfg: dict) -> list[str]:
    """用 shoplist 接口的未读数筛选/排序店铺(逻辑同 list_unread_stores)。"""
    shop_unread = api.list_shops(cfg["loop"].get("shop_page_size", 300))
    if not cfg["loop"].get("only_red_dot_stores", True):
        return list(shop_unread.keys())
    nz = [(name, n) for name, n in shop_unread.items() if n > 0]
    nz.sort(key=lambda x: x[1], reverse=True)
    return [name for name, _ in nz]


def _verify_sent_api(api, chat_id: str, shop: str, expected: str) -> bool:
    """重新拉取消息, 确认最后一条卖家消息为我们发的内容(message/list 干净可靠, 无DOM竞态)。"""
    try:
        msgs = api.get_messages(chat_id, shop)
    except Exception:
        return False
    sellers = [m for m in msgs if m["role"] == "seller" and m.get("original")]
    if not sellers:
        return False
    norm_last = "".join((sellers[-1]["original"] or "").split())
    norm_exp = "".join((expected or "").split())
    return bool(norm_exp) and norm_exp[:20] in norm_last


def _iter_api_conversations(api, shop: str, find_type: str, page_size: int,
                            tab_label: str | None = None):
    page = 1
    while True:
        try:
            conversations = api.list_conversations(
                shop, find_type, page=page, size=page_size
            )
        except Exception as exc:
            raise RuntimeError(
                f"API 会话分页失败：店铺 {shop}，标签 {tab_label or find_type}，第 {page} 页：{exc}"
            ) from exc
        if not conversations:
            return
        yield from conversations
        if len(conversations) < page_size:
            return
        page += 1


def process_all_api(api, cfg: dict, log_fn) -> dict:
    """API 版多店铺循环: 登录后用 ErpApi 收发, 判断逻辑与 process_all 完全一致。
    会话用 chat_id 直接定位(根治"会话未找到"), 发送后用 message/list 确定性验证。"""
    loop_cfg = cfg["loop"]
    max_stores = loop_cfg.get("max_stores_per_run", 0)
    max_convs = loop_cfg.get("max_convs_per_run", 0)
    conv_page_size = loop_cfg.get("conv_page_size", 50)
    sent_count = 0
    conv_count = 0
    processed = set()
    stores = _api_unread_stores(api, cfg)
    if max_stores:
        stores = stores[:max_stores]
    tabs = cfg["target"].get("tabs") or [cfg["target"].get("tab", "Unread")]
    for shop in stores:
        for tab in tabs:
            find_type = _TAB_FIND_TYPE.get(tab, tab.lower())
            convs = iter(_iter_api_conversations(
                api, shop, find_type, conv_page_size, tab_label=tab
            ))
            while not (max_convs and conv_count >= max_convs):
                c = next(convs, None)
                if c is None:
                    break
                cid = c.get("chat_id")
                if not cid or cid in processed:
                    continue
                processed.add(cid)
                conv_count += 1
                rec = _new_record(shop, cid)
                try:
                    msgs = api.get_messages(cid, shop)
                    last = extract_last_customer_message(msgs)
                    if not last or not last.get("original"):
                        rec["state"] = "异常:未读到客户消息"
                        log_fn(rec); continue
                    text = last["original"]
                    rec["customer_msg"] = text
                    order = api.get_order(cid, shop)
                    rec["order_id"] = order.get("order_id")
                    rec["status"] = order.get("status")
                    rec["logistics"] = order.get("logistics")

                    intent, reply, expected_language = _determine_reply(
                        text, order, cfg, reader=None, return_expected_language=True
                    )

                    if intent == "skip":
                        rec["state"] = "跳过:产品规格咨询"; log_fn(rec); continue
                    if intent == "risk":
                        rec["risk"] = True
                        rec["state"] = f"需要人工处理(命中:{reply})"; log_fn(rec); continue
                    if intent == "ai_error":
                        rec["risk"] = True
                        rec["state"] = f"需要人工处理(AI接口失败:{reply})"; log_fn(rec); continue

                    rec["ai_reply"] = reply
                    if sender_mod.should_auto_send(False, intent, cfg):
                        valid, reason = sender_mod.validate_reply(reply, cfg, expected_language)
                        if not valid:
                            rec["risk"] = True
                            rec["state"] = f"需要人工处理(回复校验失败:{reason})"
                            log_fn(rec); continue
                        if sent_count < cfg["send"]["max_sends_per_run"]:
                            try:
                                api.send_message(cid, shop, reply)
                                if _verify_sent_api(api, cid, shop, reply):
                                    sent_count += 1
                                    rec["sent"] = True
                                    rec["state"] = "已发送"
                                else:
                                    rec["state"] = "发送失败:发后验证未通过"
                            except Exception as se:
                                rec["state"] = "发送失败:" + str(se)[:60]
                        else:
                            rec["state"] = "达发送上限-仅生成"
                    else:
                        rec["state"] = "已生成待人工确认"
                    log_fn(rec)
                except Exception:
                    rec["state"] = "异常:" + traceback.format_exc().splitlines()[-1]
                    log_fn(rec); continue
            if max_convs and conv_count >= max_convs:
                break
    return {"stores": len(stores), "processed": len(processed),
            "sent": sent_count, "convs": conv_count}
