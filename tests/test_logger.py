from pathlib import Path
from core.logger import HEADERS, log_last_row, log_record, log_records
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


def test_log_records_appends_all_records_in_one_batch(tmp_path):
    xlsx = tmp_path / "logs.xlsx"
    records = [
        {"time": "t1", "shop": "shop-1", "conversation_id": "c1"},
        {"time": "t2", "shop": "shop-2", "conversation_id": "c2"},
    ]

    log_records(xlsx, records)

    ws = load_workbook(xlsx).active
    assert ws.max_row == 3
    assert [ws.cell(row=row, column=2).value for row in (2, 3)] == ["shop-1", "shop-2"]
    assert log_last_row(xlsx) == 3


def test_log_includes_translation_columns(tmp_path):
    xlsx = tmp_path / "logs.xlsx"
    log_record(str(xlsx), {
        "time": "t", "shop": "s", "conversation_id": "c",
        "customer_msg": "Привет", "customer_msg_zh": "你好",
        "order_id": "o", "status": "st", "logistics": "l",
        "ai_reply": "Здравствуйте", "ai_reply_zh": "您好",
        "risk": False, "state": "filled", "sent": False})
    ws = load_workbook(xlsx).active
    hdr = [c.value for c in ws[1]]
    assert "客户消息(中文)" in hdr and "AI生成回复(中文)" in hdr
    row = {hdr[i]: ws.cell(row=2, column=i + 1).value for i in range(len(hdr))}
    assert row["客户消息(中文)"] == "你好"
    assert row["AI生成回复(中文)"] == "您好"


def test_migrate_old_header_inserts_translation_columns(tmp_path):
    """旧版(11列, 无中文列)文件再写入时应自动迁移表头并对齐数据。"""
    from openpyxl import Workbook
    xlsx = tmp_path / "logs.xlsx"
    old_headers = ["处理时间", "店铺名", "会话ID", "客户消息", "订单号", "订单状态",
                   "物流状态", "AI生成回复", "风险标记", "状态", "是否已发送"]
    wb = Workbook(); ws = wb.active
    ws.append(old_headers)
    ws.append(["t", "Ozon-1", "cid", "Привет", "oid", "delivered",
               "L", "Здравствуйте", False, "filled", True])
    wb.save(xlsx)

    log_record(str(xlsx), {"time": "t2", "shop": "Ozon-2", "conversation_id": "c2",
                           "customer_msg": "m", "order_id": "o2", "status": "s2",
                           "logistics": "l2", "ai_reply": "r2",
                           "risk": False, "state": "f2", "sent": False})
    ws = load_workbook(xlsx).active
    assert [c.value for c in ws[1]] == HEADERS
    # 旧行数据应随插列对齐: 订单号仍在"订单号"列
    hdr = [c.value for c in ws[1]]
    oid_col = hdr.index("订单号") + 1
    assert ws.cell(row=2, column=oid_col).value == "oid"
    assert ws.cell(row=2, column=hdr.index("AI生成回复") + 1).value == "Здравствуйте"
