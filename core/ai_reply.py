import re

def detect_language(text: str) -> str:
    if not text:
        return "en"
    if re.search(r"[Ѐ-ӿ]", text):
        return "ru"
    if re.search(r"[一-鿿]", text):
        return "zh"
    return "en"

_INTENT_KEYWORDS = {
    "thanks": ["спасибо", "благодар", "thank", "thanks", "谢谢", "感谢"],
    "not_received": ["не получил", "не пришл", "не доставлен", "not received",
                     "didn't receive", "没有收到", "没收到", "未收到"],
    "logistics": ["когда придёт", "когда придет", "где посылка", "где заказ",
                  "отслежив", "доставка", "where is my", "tracking", "delivery",
                  "物流", "快递", "什么时候到", "发货"],
}

def classify_intent(text: str) -> str:
    if not text:
        return "other"
    low = text.lower()
    for intent in ("thanks", "not_received", "logistics"):
        if any(kw in low for kw in _INTENT_KEYWORDS[intent]):
            return intent
    return "other"
