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


def test_setup_uses_project_virtual_environment():
    text = (ROOT / "setup.ps1").read_text(encoding="utf-8")
    assert ".venv\\Scripts\\python.exe" in text
    assert "-m venv" in text
    assert "& $venvPython -m pip" in text
    assert "& $venvPython -m playwright install chromium" in text
    assert "& $venvPython -c $importCheck" in text


def test_run_scripts_require_project_virtual_environment():
    for name in ("run.bat", "运行.bat"):
        text = (ROOT / name).read_text(encoding="utf-8")
        assert ".venv\\Scripts\\python.exe" in text
        assert "main.py" in text
        assert "--api" not in text
