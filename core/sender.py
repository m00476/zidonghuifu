import random
import re
import time

from core.message_parser import parse_messages


_CYRILLIC_RE = re.compile(r"[\u0400-\u052F]")
_HAN_RE = re.compile(r"[\u4E00-\u9FFF]")
_LATIN_RE = re.compile(r"[A-Za-z]")
_LANGUAGE_PATTERNS = {"ru": _CYRILLIC_RE, "zh": _HAN_RE, "en": _LATIN_RE}
_LANGUAGE_NAMES = {"ru": "俄语", "zh": "中文", "en": "英语"}
_FIXED_TEMPLATE_INTENTS = {
    "ask_order_id", "cancel_order", "change_address", "closing",
    "extend_pickup", "product_inquiry", "urging", "wrong_product",
}


def require_auto_send_bool(cfg: dict) -> bool:
    """读取发送开关；非布尔配置必须在任何发送路径前失败。"""
    send_cfg = cfg.get("send") if isinstance(cfg, dict) else None
    auto_send = send_cfg.get("auto_send") if isinstance(send_cfg, dict) else None
    if not isinstance(auto_send, bool):
        raise RuntimeError("发送配置错误：send.auto_send 必须显式设置为布尔值 true 或 false。")
    return auto_send


def validate_reply(reply, cfg: dict, expected_language: str | None = None) -> tuple[bool, str]:
    """校验自动发送前的回复内容，返回 (是否可发送, 失败原因)。"""
    if not isinstance(reply, str) or not reply.strip():
        return False, "回复为空"

    send_cfg_raw = cfg.get("send", {})
    if send_cfg_raw is None:
        send_cfg = {}
    elif not isinstance(send_cfg_raw, dict):
        return False, "发送配置错误：必须是字典"
    else:
        send_cfg = send_cfg_raw
    if len(reply) > send_cfg.get("max_reply_chars", 1200):
        return False, "回复过长"

    expected = str(expected_language or "").strip().casefold()
    configured_raw = cfg.get("reply_language")
    if configured_raw is None:
        configured = ""
    elif not isinstance(configured_raw, str):
        return False, "回复语言配置错误：必须是字符串"
    else:
        configured = configured_raw.strip().casefold()
    language = expected or configured
    if language and language not in _LANGUAGE_PATTERNS:
        return False, "回复语言配置不支持"
    if language and not _LANGUAGE_PATTERNS[language].search(reply):
        return False, f"回复语言不符合{_LANGUAGE_NAMES[language]}要求"

    blocked_phrases_raw = send_cfg.get("blocked_reply_phrases")
    if blocked_phrases_raw is None:
        blocked_phrases = []
    elif not isinstance(blocked_phrases_raw, (list, tuple)):
        return False, "禁用短语配置错误：必须是列表或元组"
    else:
        blocked_phrases = blocked_phrases_raw
    normalized_phrases = []
    for phrase in blocked_phrases:
        if not isinstance(phrase, str):
            return False, "禁用短语配置错误：包含非字符串项"
        normalized_phrase = phrase.strip().casefold()
        if normalized_phrase:
            normalized_phrases.append(normalized_phrase)

    lowered_reply = reply.casefold()
    for phrase in normalized_phrases:
        if phrase in lowered_reply:
            return False, "回复包含禁用短语"
    return True, ""

def should_auto_send(risk: bool, intent: str, cfg: dict) -> bool:
    auto_send = require_auto_send_bool(cfg)
    reply_language = cfg.get("reply_language")
    if (reply_language is None or (isinstance(reply_language, str) and not reply_language.strip())) \
            and intent in _FIXED_TEMPLATE_INTENTS:
        return False
    return (
        auto_send
        and not risk
        and intent in cfg["high_confidence_intents"]
    )

def seller_message_count(messages: list[dict]) -> int:
    return len([m for m in messages if m["role"] == "seller" and m["original"]])


def reply_was_sent(messages: list[dict], expected_text: str,
                   previous_seller_count: int | None = None) -> bool:
    sellers = [m for m in messages if m["role"] == "seller" and m["original"]]
    if not sellers:
        return False
    if previous_seller_count is not None and len(sellers) <= previous_seller_count:
        return False
    last = sellers[-1]
    full = " ".join(p for p in (last.get("original"), last.get("translation")) if p)
    norm_full = "".join(full.split())
    norm_exp = "".join((expected_text or "").split())
    if not norm_exp:
        return False
    chunk = norm_exp[:20]
    return chunk in norm_full


def _read_messages(page, chat_selector: str) -> list[dict]:
    html = page.locator(chat_selector).inner_html()
    return parse_messages(f"<div class='chatData'>{html}</div>")


def _dismiss_autocomplete(page, sel: dict) -> None:
    """关闭输入框的历史回复自动补全浮层(会盖住发送按钮、拦截点击)。"""
    popup = sel.get("autocomplete_popup")
    try:
        if popup and page.locator(popup).count() == 0:
            return  # 没有浮层, 无需处理
        page.keyboard.press("Escape")
        if popup:
            page.wait_for_selector(popup, state="hidden", timeout=2000)
        else:
            page.wait_for_timeout(200)
    except Exception:
        pass


def send_reply(page, cfg: dict, expected_text: str) -> dict:
    sel = cfg["selectors"]
    s = cfg["send"]
    previous_seller_count = 0
    try:
        previous_seller_count = seller_message_count(_read_messages(page, sel["chat_data"]))
    except Exception:
        pass
    # 关掉可能盖住发送按钮的自动补全建议浮层(el-autocomplete)，否则点击被拦截超时
    _dismiss_autocomplete(page, sel)
    try:
        page.click(sel["send_button"])
    except Exception as e:
        return {"sent": False, "verified": False, "error": f"点击发送失败: {e}"}
    # 发送后聊天区有重渲染/刷新延迟，轮询重读直到检测到我们发的那条(最多 verify_timeout_s)。
    # 先立即检查(消息常在点击后即渲染), 查不到再按 verify_poll_s 间隔轮询, 省去固定等待。
    verify_timeout = s.get("verify_timeout_s", 12)
    poll_ms = int(s.get("verify_poll_s", 0.6) * 1000)
    deadline = time.monotonic() + verify_timeout
    verified = False
    while True:
        try:
            msgs = _read_messages(page, sel["chat_data"])
            if reply_was_sent(msgs, expected_text, previous_seller_count):
                verified = True
                break
        except Exception:
            pass
        if time.monotonic() >= deadline:
            break
        page.wait_for_timeout(poll_ms)
    time.sleep(random.uniform(s["min_delay_s"], s["max_delay_s"]))
    return {"sent": True, "verified": verified,
            "error": None if verified else "发后验证未通过"}
