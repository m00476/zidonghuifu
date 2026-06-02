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
