import sys
import types

import pytest

import main
from core import config_loader
import core


class FakeSession:
    last_instance = None

    def __init__(self, cfg):
        self.page = object()
        self.closed = False
        type(self).last_instance = self

    def start(self):
        return self

    def login(self):
        return True

    def open_console(self):
        pass

    def close(self):
        self.closed = True

    def screenshot(self, name):
        pass


def test_browser_loop_reports_and_propagates_batch_log_flush_failure(monkeypatch, capsys):
    monkeypatch.setattr(main, "BrowserSession", FakeSession)
    monkeypatch.setattr(main, "MessageReader", lambda page, cfg: object())
    monkeypatch.setattr(main, "log_last_row", lambda path: 1)
    monkeypatch.setattr(main.store_navigator, "process_all",
                        lambda session, reader, cfg, append: {"sent": 1})
    monkeypatch.setattr(main, "log_records",
                        lambda path, records: (_ for _ in ()).throw(OSError("disk full")))
    monkeypatch.setattr(main, "_auto_report", lambda summary, start_row: pytest.fail("report should not run"))
    monkeypatch.setattr(main, "_write_daily_report", lambda **kwargs: None)
    monkeypatch.setattr(main.sys.stdin, "isatty", lambda: False)

    with pytest.raises(OSError, match="disk full"):
        main.run_loop({})

    assert "batch log flush failed" in capsys.readouterr().out.lower()
    assert FakeSession.last_instance.closed


def test_api_loop_reports_and_propagates_batch_log_flush_failure(monkeypatch, capsys):
    fake_erp_api = types.SimpleNamespace(
        login=lambda site, user, password: "token",
        ErpApi=lambda endpoint, token, user: object(),
    )
    monkeypatch.setattr(core, "erp_api", fake_erp_api, raising=False)
    monkeypatch.setitem(sys.modules, "core.erp_api", fake_erp_api)
    monkeypatch.setattr(main, "log_last_row", lambda path: 1)
    monkeypatch.setattr(config_loader, "resolve_account_credentials",
                        lambda cfg: ("user", "password"))
    monkeypatch.setattr(main.store_navigator, "process_all_api",
                        lambda api, cfg, append: {"sent": 1})
    monkeypatch.setattr(main, "log_records",
                        lambda path, records: (_ for _ in ()).throw(OSError("disk full")))
    monkeypatch.setattr(main, "_auto_report", lambda summary, start_row: pytest.fail("report should not run"))
    monkeypatch.setattr(main, "_write_daily_report", lambda **kwargs: None)

    with pytest.raises(OSError, match="disk full"):
        main.run_loop_api({"site": {"login_url": "https://example.test"}})

    assert "batch log flush failed" in capsys.readouterr().out.lower()


def test_api_initialization_failure_writes_error_daily_report(monkeypatch):
    monkeypatch.setattr(main, "log_last_row", lambda path: 1)
    monkeypatch.setattr(
        config_loader,
        "resolve_account_credentials",
        lambda cfg: (_ for _ in ()).throw(RuntimeError("credentials missing")),
    )
    monkeypatch.setattr(main, "log_records", lambda path, records: None)
    monkeypatch.setattr(main, "_auto_report", lambda summary, start_row: None)
    written = {}

    def fake_write_run_report(path, **kwargs):
        written["path"] = path
        written.update(kwargs)

    monkeypatch.setattr(main, "write_run_report", fake_write_run_report)

    with pytest.raises(RuntimeError, match="credentials missing"):
        main.run_loop_api({"site": {"login_url": "https://example.test"}})

    assert written["status"] == "异常"
    assert written["mode"] == "api"


def test_auto_report_prints_structured_report_counts_and_errors(monkeypatch, capsys):
    fake_report = types.SimpleNamespace(generate_report=lambda **kwargs: {
        "path": "data/report.md",
        "rows": 4,
        "translated": 3,
        "translation_failures": 1,
        "errors": ["translation failed: timeout"],
    })
    monkeypatch.setitem(sys.modules, "core.report", fake_report)

    main._auto_report({"sent": 1}, 2)

    output = capsys.readouterr().out
    assert "data/report.md" in output
    assert "rows=4" in output
    assert "translated=3" in output
    assert "translation_failures=1" in output
    assert "translation failed: timeout" in output


def test_browser_loop_writes_daily_report_after_normal_run(monkeypatch):
    monkeypatch.setattr(main, "BrowserSession", FakeSession)
    monkeypatch.setattr(main, "MessageReader", lambda page, cfg: object())
    monkeypatch.setattr(main, "log_last_row", lambda path: 1)
    monkeypatch.setattr(main.store_navigator, "process_all",
                        lambda session, reader, cfg, append: {"processed": 2, "sent": 1})
    monkeypatch.setattr(main, "log_records", lambda path, records: None)
    monkeypatch.setattr(main, "_auto_report", lambda summary, start_row: {"rows": 2})
    monkeypatch.setattr(main.sys.stdin, "isatty", lambda: False)
    written = {}

    def fake_write_run_report(path, **kwargs):
        written["path"] = path
        written.update(kwargs)

    monkeypatch.setattr(main, "write_run_report", fake_write_run_report)

    summary = main.run_loop({})

    assert summary == {"processed": 2, "sent": 1}
    assert written["path"] == "data/运行日报.md"
    assert written["status"] == "完成"
    assert written["mode"] == "browser"
    assert written["summary"] == summary
    assert written["report_result"] == {"rows": 2}


def test_api_loop_preserves_runtime_exception_when_daily_report_write_fails(monkeypatch, capsys):
    fake_erp_api = types.SimpleNamespace(
        login=lambda site, user, password: "token",
        ErpApi=lambda endpoint, token, user: object(),
    )
    monkeypatch.setattr(core, "erp_api", fake_erp_api, raising=False)
    monkeypatch.setitem(sys.modules, "core.erp_api", fake_erp_api)
    monkeypatch.setattr(main, "log_last_row", lambda path: 1)
    monkeypatch.setattr(config_loader, "resolve_account_credentials",
                        lambda cfg: ("user", "password"))
    monkeypatch.setattr(main.store_navigator, "process_all_api",
                        lambda api, cfg, append: (_ for _ in ()).throw(RuntimeError("ERP unavailable")))
    monkeypatch.setattr(main, "log_records", lambda path, records: None)
    monkeypatch.setattr(main, "_auto_report", lambda summary, start_row: None)
    monkeypatch.setattr(main, "write_run_report",
                        lambda path, **kwargs: (_ for _ in ()).throw(OSError("report disk full")))

    with pytest.raises(RuntimeError, match="ERP unavailable"):
        main.run_loop_api({"site": {"login_url": "https://example.test"}})

    output = capsys.readouterr().out
    assert "日报生成跳过" in output
    assert "report disk full" in output


@pytest.mark.parametrize("value", ["false", "true", 0, 1, None])
def test_select_run_mode_rejects_non_boolean_auto_send_before_mode_selection(value):
    cfg = {"send": {"auto_send": value}}

    with pytest.raises(RuntimeError, match="发送配置错误.*auto_send.*布尔值"):
        main.select_run_mode([], cfg)


def test_select_run_mode_uses_boolean_auto_send_when_no_mode_is_specified():
    assert main.select_run_mode([], {"send": {"auto_send": True}}) == "api"
    assert main.select_run_mode([], {"send": {"auto_send": False}}) == "browser"
