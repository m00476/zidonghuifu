from core.config_loader import load_config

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
