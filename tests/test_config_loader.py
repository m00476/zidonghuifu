from core.config_loader import load_config

def test_load_config_reads_selectors_and_target():
    cfg = load_config("config.yaml")
    assert cfg["target"]["shop"] == "Ozon-817"
    assert cfg["selectors"]["input_box"] == "textarea.el-textarea__inner"
    assert "退款" in cfg["risk_keywords"]
