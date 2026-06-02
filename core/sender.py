import random
import time

from core.message_parser import parse_messages

def should_auto_send(risk: bool, intent: str, cfg: dict) -> bool:
    return (
        bool(cfg["send"]["auto_send"])
        and not risk
        and intent in cfg["high_confidence_intents"]
    )

def reply_was_sent(messages: list[dict], expected_text: str) -> bool:
    sellers = [m for m in messages if m["role"] == "seller" and m["original"]]
    if not sellers:
        return False
    last = sellers[-1]
    full = " ".join(p for p in (last.get("original"), last.get("translation")) if p)
    norm_full = "".join(full.split())
    norm_exp = "".join((expected_text or "").split())
    if not norm_exp:
        return False
    chunk = norm_exp[:20]
    return chunk in norm_full

def send_reply(page, cfg: dict, expected_text: str) -> dict:
    sel = cfg["selectors"]
    s = cfg["send"]
    try:
        page.click(sel["send_button"])
    except Exception as e:
        return {"sent": False, "verified": False, "error": f"点击发送失败: {e}"}
    page.wait_for_timeout(2500)
    try:
        html = page.locator(sel["chat_data"]).inner_html()
        msgs = parse_messages(f"<div class='chatData'>{html}</div>")
        verified = reply_was_sent(msgs, expected_text)
    except Exception:
        verified = False
    time.sleep(random.uniform(s["min_delay_s"], s["max_delay_s"]))
    return {"sent": True, "verified": verified,
            "error": None if verified else "发后验证未通过"}
