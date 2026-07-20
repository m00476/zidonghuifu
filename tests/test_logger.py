from pathlib import Path
import core.logger as logger
from core.logger import HEADERS, _FIELD_ORDER, log_last_row, log_record, log_records
from openpyxl import Workbook, load_workbook
from openpyxl.utils import get_column_letter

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


def test_log_adds_agent_review_dropdown_to_full_column(tmp_path):
    xlsx = tmp_path / "logs.xlsx"

    log_record(xlsx, {"time": "t", "shop": "s", "conversation_id": "c"})
    log_record(xlsx, {"time": "t2", "shop": "s", "conversation_id": "c2"})

    ws = load_workbook(xlsx).active
    validations = list(ws.data_validations.dataValidation)
    validation = next(
        validation for validation in validations
        if validation.formula1 == '"采用,修改后采用,未采用"'
    )
    assert validation.type == "list"
    review_column = HEADERS.index("人工结果") + 1
    column_letter = get_column_letter(review_column)
    assert validation.sqref == f"{column_letter}2:{column_letter}1048576"
    assert validation.formula1 == '"采用,修改后采用,未采用"'


def test_log_adds_feedback_columns_and_reason_dropdown_without_duplicates(tmp_path):
    xlsx = tmp_path / "logs.xlsx"

    log_record(xlsx, {"time": "t", "shop": "s", "conversation_id": "c"})
    log_record(xlsx, {"time": "t2", "shop": "s", "conversation_id": "c2"})

    ws = load_workbook(xlsx).active
    assert HEADERS[-3:] == ["人工结果", "未采用原因", "人工备注"]
    assert _FIELD_ORDER[-3:] == [
        "agent_review_result", "agent_review_reason", "agent_review_note",
    ]
    assert [cell.value for cell in ws[1]][-3:] == HEADERS[-3:]

    validations = [
        validation for validation in ws.data_validations.dataValidation
        if validation.formula1 == '"信息不准确,语气不合适,承诺不合规,理解错误,内容不完整,其他"'
    ]
    assert len(validations) == 1
    reason_column = HEADERS.index("未采用原因") + 1
    column_letter = get_column_letter(reason_column)
    assert validations[0].type == "list"
    assert validations[0].sqref == f"{column_letter}2:{column_letter}1048576"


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


def test_log_writes_agent_audit_columns_in_append_only_order(tmp_path):
    xlsx = tmp_path / "logs.xlsx"
    agent_fields = [
        "agent_intent", "agent_confidence", "agent_tools", "agent_reason",
        "agent_reply", "agent_action", "agent_error_category", "agent_latency_ms",
        "agent_model", "agent_review_result", "agent_review_reason", "agent_review_note",
    ]
    record = {
        "time": "t", "shop": "s", "conversation_id": "c", "customer_msg": "m",
        "agent_intent": "查询物流", "agent_confidence": 0.93,
        "agent_tools": "get_tracking", "agent_reason": "订单正在运输",
        "agent_reply": "草稿", "agent_action": "manual_review",
        "agent_error_category": "", "agent_latency_ms": 17,
        "agent_model": "deepseek-chat", "agent_review_result": "approved",
    }

    log_record(xlsx, record)

    ws = load_workbook(xlsx).active
    assert _FIELD_ORDER[-12:] == agent_fields
    assert [cell.value for cell in ws[1]][-12:] == [
        "Agent意图", "Agent置信度", "Agent工具", "Agent原因", "Agent草稿",
        "Agent动作", "Agent错误分类", "Agent耗时(ms)", "Agent模型", "人工结果",
        "未采用原因", "人工备注",
    ]
    values = {header: ws.cell(row=2, column=index + 1).value
              for index, header in enumerate(HEADERS)}
    assert values["Agent置信度"] == 0.93
    assert values["Agent原因"] == "订单正在运输"
    assert values["Agent模型"] == "deepseek-chat"


def test_migrate_current_log_appends_missing_agent_columns_without_moving_old_values(tmp_path):
    xlsx = tmp_path / "logs.xlsx"
    old_headers = HEADERS[:13]
    old_row = [f"old-{index}" for index in range(len(old_headers))]
    wb = Workbook()
    ws = wb.active
    ws.append(old_headers)
    ws.append(old_row)
    wb.save(xlsx)

    log_record(xlsx, {"time": "new"})

    ws = load_workbook(xlsx).active
    assert [cell.value for cell in ws[1]] == HEADERS
    assert [cell.value for cell in ws[2]] == old_row + [None] * (len(HEADERS) - len(old_headers))


def test_log_backs_up_existing_default_log_before_writing_and_keeps_latest_30(tmp_path, monkeypatch):
    default_log = tmp_path / "data" / "logs.xlsx"
    backup_dir = tmp_path / "data" / "backups"
    monkeypatch.setattr(logger, "DEFAULT_LOG_PATH", default_log)
    monkeypatch.setattr(logger, "BACKUP_DIR", backup_dir)

    log_record(default_log, {"time": "original"})
    for index in range(31):
        (backup_dir / f"logs_20260720_{index:02d}.xlsx").parent.mkdir(parents=True, exist_ok=True)
        (backup_dir / f"logs_20260720_{index:02d}.xlsx").touch()

    log_record(default_log, {"time": "new"})

    backups = sorted(backup_dir.glob("logs_*.xlsx"))
    assert len(backups) == 30
    copied_backup = next(backup for backup in backups if backup.stat().st_size > 0)
    assert load_workbook(copied_backup).active.cell(row=2, column=1).value == "original"
    assert load_workbook(default_log).active.max_row == 3


def test_log_does_not_back_up_new_default_or_non_default_logs(tmp_path, monkeypatch):
    default_log = tmp_path / "data" / "logs.xlsx"
    backup_dir = tmp_path / "data" / "backups"
    monkeypatch.setattr(logger, "DEFAULT_LOG_PATH", default_log)
    monkeypatch.setattr(logger, "BACKUP_DIR", backup_dir)

    log_record(default_log, {"time": "new-default"})
    log_record(tmp_path / "other.xlsx", {"time": "other"})

    assert not backup_dir.exists()


def test_log_stops_before_writing_default_log_when_backup_fails(tmp_path, monkeypatch):
    default_log = tmp_path / "data" / "logs.xlsx"
    monkeypatch.setattr(logger, "DEFAULT_LOG_PATH", default_log)
    log_record(default_log, {"time": "original"})

    def fail_copy(*args, **kwargs):
        raise OSError("backup unavailable")

    monkeypatch.setattr(logger.shutil, "copy2", fail_copy)

    import pytest
    with pytest.raises(OSError, match="backup unavailable"):
        log_record(default_log, {"time": "new"})

    assert load_workbook(default_log).active.max_row == 2
