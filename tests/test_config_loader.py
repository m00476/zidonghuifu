import pytest

from core.config_loader import load_config, resolve_account_credentials

def test_load_config_reads_selectors_and_target():
    cfg = load_config("config.yaml")
    assert cfg["target"]["shop"] == "Ozon-817"
    assert cfg["selectors"]["input_box"] == "textarea.el-textarea__inner"
    assert "退款" in cfg["risk_keywords"]

def test_config_has_send_and_loop_sections():
    cfg = load_config("config.yaml")
    assert isinstance(cfg["send"]["auto_send"], bool)  # 用户可配置, 不锁死值
    assert cfg["send"]["max_sends_per_run"] == 50
    assert isinstance(cfg["send"]["min_delay_s"], (int, float))
    assert cfg["loop"]["only_red_dot_stores"] in (True, False)
    assert "logistics" in cfg["high_confidence_intents"]
    assert "cancel_order" in cfg["high_confidence_intents"]
    assert "wrong_product" in cfg["high_confidence_intents"]

def test_config_loop_full_store_limits():
    cfg = load_config("config.yaml")
    assert cfg["loop"]["shop_page_size"] == 300
    assert cfg["loop"]["max_stores_per_run"] == 20
    assert cfg["loop"]["max_convs_per_run"] == 100

def test_config_closing_section():
    cfg = load_config("config.yaml")
    assert cfg["closing_reply"].startswith("Спасибо")
    assert "спасибо" in cfg["closing_keywords"]
    assert "谢谢" in cfg["closing_keywords"]
    assert cfg["closing_max_len"] == 12
    assert "closing" in cfg["high_confidence_intents"]


def test_account_credentials_come_from_environment(monkeypatch):
    cfg = {"account": {"username_env": "ERP_USERNAME", "password_env": "ERP_PASSWORD"}}
    monkeypatch.setenv("ERP_USERNAME", "demo-user")
    monkeypatch.setenv("ERP_PASSWORD", "demo-pass")

    assert resolve_account_credentials(cfg) == ("demo-user", "demo-pass")


def test_account_credentials_fail_when_missing(monkeypatch):
    cfg = {"account": {"username_env": "ERP_USERNAME", "password_env": "ERP_PASSWORD"}}
    monkeypatch.delenv("ERP_USERNAME", raising=False)
    monkeypatch.delenv("ERP_PASSWORD", raising=False)

    with pytest.raises(RuntimeError, match="ERP_USERNAME, ERP_PASSWORD"):
        resolve_account_credentials(cfg)


def test_config_defaults_to_manual_review_before_send():
    cfg = load_config("config.yaml")
    assert cfg["send"]["auto_send"] is False
    assert cfg["account"]["username_env"] == "ERP_USERNAME"
    assert cfg["account"]["password_env"] == "ERP_PASSWORD"


def test_config_has_enabled_agent_assistant_defaults():
    cfg = load_config("config.yaml")

    assert cfg["agent"] == {
        "enabled": True,
        "mode": "shadow",
        "min_confidence": 0.85,
        "max_tools_per_run": 4,
        "context_messages": 10,
        "fallback_to_rules": True,
    }


def test_config_enables_agent_shadow_mode_with_manual_send_only():
    cfg = load_config("config.yaml")

    assert cfg["agent"]["enabled"] is True
    assert cfg["agent"]["mode"] == "shadow"
    assert cfg["send"]["auto_send"] is False
