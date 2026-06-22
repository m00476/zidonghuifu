import random
import time

from core.message_parser import parse_messages

def should_auto_send(risk: bool, intent: str, cfg: dict) -> bool:
    return (
        bool(cfg["send"]["auto_send"])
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
    try:
        page.wait_for_function(
            """({selector, previous}) => {
                const root = document.querySelector(selector);
                if (!root) return false;
                const sellers = [...root.querySelectorAll('.chartItem')]
                    .filter(item => !item.classList.contains('system') && item.textContent.trim());
                return sellers.length > previous;
            }""",
            {"selector": sel["chat_data"], "previous": previous_seller_count},
            timeout=8000,
        )
    except Exception:
        page.wait_for_timeout(1000)
    try:
        msgs = _read_messages(page, sel["chat_data"])
        verified = reply_was_sent(msgs, expected_text, previous_seller_count)
    except Exception:
        verified = False
    time.sleep(random.uniform(s["min_delay_s"], s["max_delay_s"]))
    return {"sent": True, "verified": verified,
            "error": None if verified else "发后验证未通过"}
