from pathlib import Path
from core.logger import log_record, HEADERS
from openpyxl import load_workbook

def test_log_creates_file_with_headers_and_row(tmp_path):
    xlsx = tmp_path / "logs.xlsx"
    log_record(str(xlsx), {
        "time": "2026-06-01 10:00:00", "shop": "Ozon-817",
        "conversation_id": "abc", "customer_msg": "Привет",
        "order_id": "06855428-0282-1", "status": "delivered",
        "logistics": "Check Logistics Detail", "ai_reply": "Здравствуйте",
        "risk": False, "state": "filled", "sent": False,
    })
    wb = load_workbook(xlsx)
    ws = wb.active
    assert [c.value for c in ws[1]] == HEADERS
    assert ws.cell(row=2, column=2).value == "Ozon-817"

def test_log_appends_second_row(tmp_path):
    xlsx = tmp_path / "logs.xlsx"
    rec = {"time": "t", "shop": "s", "conversation_id": "c", "customer_msg": "m",
           "order_id": "o", "status": "st", "logistics": "l", "ai_reply": "r",
           "risk": False, "state": "filled", "sent": False}
    log_record(str(xlsx), rec)
    log_record(str(xlsx), rec)
    wb = load_workbook(xlsx)
    assert wb.active.max_row == 3
