from core import store_navigator


def test_determine_reply_marks_ai_failure_for_manual_handling(monkeypatch):
    def fail_generate(*args, **kwargs):
        raise RuntimeError("DeepSeek 接口调用失败: timeout")

    monkeypatch.setattr(store_navigator.ai_reply, "generate_reply", fail_generate)
    cfg = {
        "reply_language": "ru",
        "risk_keywords": [],
        "closing_keywords": [],
        "product_skip_keywords": [],
        "change_address_keywords": [],
        "extend_pickup_keywords": [],
        "wrong_product_keywords": [],
        "cancel_keywords": [],
        "product_inquiry_keywords": [],
        "deepseek": {},
    }

    intent, reply = store_navigator._determine_reply("hello", {"order_id": "X", "products": []}, cfg)

    assert intent == "ai_error"
    assert "DeepSeek 接口调用失败" in reply
