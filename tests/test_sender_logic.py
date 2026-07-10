import copy

from core.config_loader import load_config
from core.sender import should_auto_send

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
