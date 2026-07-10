from core.config_loader import load_config
from core.risk import detect_risk
from core.store_navigator import _determine_reply

KW = ["退款", "投诉", "верните деньги", "возврат", "refund"]
CFG = load_config("config.yaml")
ORDER = {"order_id": "TEST-ORDER", "products": []}

def test_refund_russian_triggers_risk():
    hit, matched = detect_risk("Верните деньги за товар", KW)
    assert hit is True
    assert matched

def test_normal_logistics_no_risk():
    hit, matched = detect_risk("Когда придёт мой заказ?", KW)
    assert hit is False
    assert matched == []

def test_case_insensitive():
    hit, _ = detect_risk("I want a REFUND please", KW)
    assert hit is True


def test_wrong_product_risk_routes_to_risk_first():
    intent, _ = _determine_reply("Мне прислали не тот товар", ORDER, CFG)
    assert intent == "risk"


def test_risk_routes_before_product_skip():
    intent, _ = _determine_reply(
        "Есть другие цвета? Хочу возврат денег", ORDER, CFG)
    assert intent == "risk"
