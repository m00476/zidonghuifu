from openpyxl import Workbook

from core.logger import HEADERS
from core.report import generate_report
from scripts import make_report


def _write_logs(path, records):
    wb = Workbook()
    ws = wb.active
    ws.append(HEADERS)
    for record in records:
        ws.append(record)
    wb.save(path)


def test_generate_report_start_row_excludes_existing_rows(tmp_path):
    logs = tmp_path / "logs.xlsx"
    report = tmp_path / "report.md"
    _write_logs(logs, [
        ["old", "old-shop", "old-id", "old message", None, "old-order", "sent", None,
         "old reply", None, False, "sent", True],
        ["new", "new-shop", "new-id", "new message", None, "new-order", "sent", None,
         "new reply", None, False, "sent", True],
    ])

    result = generate_report(start_row=3, do_translate=False, log_xlsx=logs, out_md=report)

    assert result == {
        "path": str(report),
        "rows": 1,
        "translated": 0,
        "translation_failures": 0,
        "errors": [],
    }
    content = report.read_text(encoding="utf-8")
    assert "new-shop" in content
    assert "old-shop" not in content


def test_generate_report_without_log_returns_empty_result(tmp_path):
    result = generate_report(do_translate=False, log_xlsx=tmp_path / "missing.xlsx",
                             out_md=tmp_path / "report.md")

    assert result == {
        "path": None,
        "rows": 0,
        "translated": 0,
        "translation_failures": 0,
        "errors": [],
    }


def test_manual_report_script_prints_structured_result(monkeypatch, capsys):
    monkeypatch.setattr(make_report, "generate_report", lambda **kwargs: {
        "path": "data/report.md",
        "rows": 3,
        "translated": 2,
        "translation_failures": 1,
        "errors": ["translation failed: timeout"],
    })
    monkeypatch.setattr(make_report.sys, "argv", ["make_report.py", "3", "--no-translate"])

    make_report.main()

    output = capsys.readouterr().out
    assert "data/report.md" in output
    assert "rows=3" in output
    assert "translated=2" in output
    assert "translation_failures=1" in output
    assert "translation failed: timeout" in output
    assert "{'path'" not in output


def test_manual_report_script_reports_missing_log_without_not_found_message(monkeypatch, capsys):
    monkeypatch.setattr(make_report, "generate_report", lambda **kwargs: {
        "path": None,
        "rows": 0,
        "translated": 0,
        "translation_failures": 0,
        "errors": [],
    })
    monkeypatch.setattr(make_report.sys, "argv", ["make_report.py"])

    make_report.main()

    output = capsys.readouterr().out
    assert "not found" not in output.lower()
    assert "rows=0" in output


def test_generate_report_counts_each_untranslated_cell_and_sanitizes_errors(tmp_path, monkeypatch):
    logs = tmp_path / "logs.xlsx"
    report = tmp_path / "report.md"
    _write_logs(logs, [
        ["time", "shop", "id-1", "customer secret", None, "order", "sent", None,
         "reply secret", None, False, "sent", True],
        ["time", "shop", "id-2", "customer secret", None, "order", "sent", None,
         "reply secret", None, False, "sent", True],
    ])
    monkeypatch.setattr("core.report.load_config", lambda path: {"deepseek": {}})

    def fail_translation(text, cfg):
        raise RuntimeError(f"response={text}; api_key=sk-secret")

    monkeypatch.setattr("core.report.ai_reply.translate_text", fail_translation)

    result = generate_report(log_xlsx=logs, out_md=report)

    assert result["translated"] == 0
    assert result["translation_failures"] == 4
    assert result["errors"] == ["translation failed"]
