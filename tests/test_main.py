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


def test_daily_report_archives_successful_report_with_shared_end_time(monkeypatch):
    written = {}
    archived = {}

    def fake_write_run_report(path, **kwargs):
        written["path"] = path
        written.update(kwargs)

    def fake_archive_run_report(report_path, history_dir, ended_at):
        archived["report_path"] = report_path
        archived["history_dir"] = history_dir
        archived["ended_at"] = ended_at

    calls = []

    def fake_strftime(format_string):
        calls.append(format_string)
        return "2026-07-20 12:34:56"

    monkeypatch.setattr(main, "write_run_report", fake_write_run_report)
    monkeypatch.setattr(main, "archive_run_report", fake_archive_run_report)
    monkeypatch.setattr(main.time, "strftime", fake_strftime)

    main._write_daily_report(
        status="完成",
        mode="api",
        started_at="2026-07-20 12:00:00",
        summary={"sent": 1},
        report_result={"rows": 1},
    )

    assert written["path"] == main.RUN_DAILY_REPORT
    assert written["ended_at"] == "2026-07-20 12:34:56"
    assert archived == {
        "report_path": main.RUN_DAILY_REPORT,
        "history_dir": main.RUN_HISTORY_DIR,
        "ended_at": written["ended_at"],
    }
    assert calls == ["%Y-%m-%d %H:%M:%S"]


def test_daily_report_ignores_archive_failure(monkeypatch, capsys):
    monkeypatch.setattr(main, "write_run_report", lambda path, **kwargs: None)
    monkeypatch.setattr(
        main,
        "archive_run_report",
        lambda report_path, history_dir, ended_at: (_ for _ in ()).throw(OSError("history disk full")),
    )

    main._write_daily_report(
        status="完成",
        mode="browser",
        started_at="2026-07-20 12:00:00",
        summary=None,
        report_result=None,
    )

    assert "历史日报归档跳过: history disk full" in capsys.readouterr().out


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
