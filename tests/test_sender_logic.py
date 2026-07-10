import copy

from core.config_loader import load_config
from core.sender import should_auto_send, validate_reply

CFG = {"send": {"auto_send": True},
       "high_confidence_intents": ["thanks", "logistics", "not_received", "urging"]}
CFG_OFF = {"send": {"auto_send": False},
           "high_confidence_intents": ["thanks", "logistics", "not_received", "urging"]}

def test_high_confidence_non_risk_sends():
    assert should_auto_send(False, "logistics", CFG) is True

def test_other_intent_never_sends():
    assert should_auto_send(False, "other", CFG) is False


def test_real_config_does_not_auto_send_other():
    cfg = copy.deepcopy(load_config("config.yaml"))
    cfg["send"]["auto_send"] = True

    assert "other" not in cfg["high_confidence_intents"]
    assert should_auto_send(False, "other", cfg) is False

def test_risk_never_sends():
    assert should_auto_send(True, "logistics", CFG) is False

def test_auto_send_off_never_sends():
    assert should_auto_send(False, "thanks", CFG_OFF) is False


def test_validate_reply_rejects_empty_text():
    assert validate_reply("   ", {"reply_language": "ru", "send": {}}) == (False, "回复为空")


def test_validate_reply_rejects_text_over_configured_limit():
    cfg = {"reply_language": "ru", "send": {"max_reply_chars": 5}}

    assert validate_reply("Привет!", cfg) == (False, "回复过长")


def test_validate_reply_rejects_non_cyrillic_russian_reply():
    cfg = {"reply_language": "ru", "send": {}}

    assert validate_reply("Hello, customer.", cfg) == (False, "回复语言不符合俄语要求")


def test_validate_reply_rejects_configured_blocked_phrase():
    cfg = {
        "reply_language": "ru",
        "send": {"blocked_reply_phrases": ["system prompt"]},
    }

    assert validate_reply("Это system prompt.", cfg) == (False, "回复包含禁用短语")


def test_validate_reply_accepts_normal_russian_reply():
    cfg = {"reply_language": "ru", "send": {"max_reply_chars": 1200}}

    assert validate_reply("Здравствуйте! Спасибо за сообщение.", cfg) == (True, "")
