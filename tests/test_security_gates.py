import ast
import importlib.util
from pathlib import Path
import re

import pytest


ROOT = Path(__file__).resolve().parents[1]
SMOKE_SEND_SCRIPT = ROOT / "scripts" / "smoke_send_one.py"
RECON_DIR = ROOT / "_recon"


def _load_smoke_send_module():
    source = SMOKE_SEND_SCRIPT.read_text(encoding="utf-8")
    assert "def allow_smoke_send" in source
    spec = importlib.util.spec_from_file_location("smoke_send_one", SMOKE_SEND_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    ("argv", "environment_value", "expected"),
    [
        ([], None, False),
        (["--confirm-send"], None, False),
        ([], "YES", False),
        (["--confirm-send"], "no", False),
        (["--confirm-send"], "YES", True),
    ],
)
def test_smoke_send_requires_confirmation_flag_and_environment_switch(
    monkeypatch, argv, environment_value, expected
):
    if environment_value is None:
        monkeypatch.delenv("ALLOW_SMOKE_SEND", raising=False)
    else:
        monkeypatch.setenv("ALLOW_SMOKE_SEND", environment_value)

    module = _load_smoke_send_module()

    assert module.allow_smoke_send(argv) is expected


def test_smoke_send_module_does_not_start_browser_when_imported(monkeypatch):
    module = _load_smoke_send_module()

    class BrowserMustNotStart:
        def __init__(self, *_args, **_kwargs):
            raise AssertionError("importing the script must not start a browser")

    monkeypatch.setattr(module, "BrowserSession", BrowserMustNotStart)
    assert module.allow_smoke_send([]) is False


def test_recon_scripts_have_no_hardcoded_credential_assignment():
    credential_names = {"password", "passwd", "username", "user", "account"}
    violations = []

    for path in RECON_DIR.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, (ast.Assign, ast.AnnAssign)):
                continue
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if not any(
                isinstance(target, ast.Name) and target.id.lower() in credential_names
                for target in targets
            ):
                continue
            value = node.value
            if isinstance(value, ast.Constant) and isinstance(value.value, str) and value.value:
                violations.append(f"{path.name}:{node.lineno}")

    assert not violations, "hardcoded credential assignments: " + ", ".join(violations)


def test_recon_scripts_use_their_environment_credentials_consistently():
    scripts = (
        "explore_chat.py",
        "explore_chat2.py",
        "explore_login.py",
        "explore_message.py",
        "keep_open.py",
    )

    for script in scripts:
        source = (RECON_DIR / script).read_text(encoding="utf-8")
        assert 'os.getenv("ERP_USERNAME")' in source
        assert 'os.getenv("ERP_PASSWORD")' in source
        assert "Missing required environment variables" in source
        assert not re.search(r"\bACCOUNT\b", source)
        assert not re.search(r"\bPASSWORD\b", source)
