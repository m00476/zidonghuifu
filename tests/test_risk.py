from core.risk import detect_risk

KW = ["退款", "投诉", "верните деньги", "возврат", "refund"]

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
