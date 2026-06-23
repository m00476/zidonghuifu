from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_one_click_deploy_entry_exists():
    bat = ROOT / "一键部署.bat"
    assert bat.exists()
    text = bat.read_text(encoding="utf-8")
    assert "setup.ps1" in text
    assert "ExecutionPolicy Bypass" in text


def test_setup_collects_all_required_env_values():
    text = (ROOT / "setup.ps1").read_text(encoding="utf-8")
    assert "DEEPSEEK_API_KEY" in text
    assert "ERP_USERNAME" in text
    assert "ERP_PASSWORD" in text
    assert "auto_send: false" in text
