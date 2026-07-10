from openpyxl import Workbook

from core.logger import HEADERS
from core.report import generate_report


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
