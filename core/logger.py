from datetime import datetime
from pathlib import Path
import shutil
from openpyxl import Workbook, load_workbook
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.utils import get_column_letter

HEADERS = ["处理时间", "店铺名", "会话ID", "客户消息", "客户消息(中文)", "订单号",
           "订单状态", "物流状态", "AI生成回复", "AI生成回复(中文)", "风险标记",
           "状态", "是否已发送", "Agent意图", "Agent置信度", "Agent工具", "Agent原因",
           "Agent草稿", "Agent动作", "Agent错误分类", "Agent耗时(ms)", "Agent模型", "人工结果"]

_FIELD_ORDER = ["time", "shop", "conversation_id", "customer_msg", "customer_msg_zh",
                "order_id", "status", "logistics", "ai_reply", "ai_reply_zh",
                "risk", "state", "sent", "agent_intent", "agent_confidence", "agent_tools",
                "agent_reason", "agent_reply", "agent_action", "agent_error_category",
                "agent_latency_ms", "agent_model", "agent_review_result"]

_AGENT_REVIEW_HEADER = "人工结果"
_AGENT_REVIEW_FORMULA = '"采用,修改后采用,未采用"'
_AGENT_REVIEW_REASON_HEADER = "未采用原因"
_AGENT_REVIEW_REASON_FORMULA = '"信息不准确,语气不合适,承诺不合规,理解错误,内容不完整,其他"'
_LEGACY_HEADERS_COUNT = 13
DEFAULT_LOG_PATH = Path("data") / "logs.xlsx"
BACKUP_DIR = DEFAULT_LOG_PATH.parent / "backups"
BACKUP_LIMIT = 30

HEADERS.extend([_AGENT_REVIEW_REASON_HEADER, "人工备注"])
_FIELD_ORDER.extend(["agent_review_reason", "agent_review_note"])


def _ensure_list_validation(ws, header: str, formula: str) -> None:
    try:
        column = [cell.value for cell in ws[1]].index(header) + 1
    except ValueError:
        return

    column_letter = get_column_letter(column)
    expected_range = f"{column_letter}2:{column_letter}1048576"
    for validation in ws.data_validations.dataValidation:
        if (validation.type == "list" and validation.formula1 == formula
                and str(validation.sqref) == expected_range):
            return

    validation = DataValidation(type="list", formula1=formula, allow_blank=True)
    validation.add(expected_range)
    ws.add_data_validation(validation)


def _ensure_agent_review_validation(ws) -> None:
    _ensure_list_validation(ws, _AGENT_REVIEW_HEADER, _AGENT_REVIEW_FORMULA)
    _ensure_list_validation(ws, _AGENT_REVIEW_REASON_HEADER, _AGENT_REVIEW_REASON_FORMULA)


def _migrate_header(ws) -> None:
    """把旧版(无中文列)表头升级为新表头: 在 客户消息 / AI生成回复 后各插一列。
    已是新表头则不动。"""
    current = [c.value for c in ws[1]]
    if current == HEADERS:
        _ensure_agent_review_validation(ws)
        return
    if "客户消息" in current and "客户消息(中文)" not in current:
        ci = current.index("客户消息") + 1            # 1-based
        ws.insert_cols(ci + 1)
        ws.cell(row=1, column=ci + 1, value="客户消息(中文)")
        hdr = [c.value for c in ws[1]]
        if "AI生成回复" in hdr and "AI生成回复(中文)" not in hdr:
            ai = hdr.index("AI生成回复") + 1
            ws.insert_cols(ai + 1)
            ws.cell(row=1, column=ai + 1, value="AI生成回复(中文)")
    current = [c.value for c in ws[1]]
    for header in HEADERS[_LEGACY_HEADERS_COUNT:]:
        if header not in current:
            ws.cell(row=1, column=ws.max_column + 1, value=header)
            current.append(header)
    _ensure_agent_review_validation(ws)


def _is_default_log_path(path: Path) -> bool:
    return path.resolve() == DEFAULT_LOG_PATH.resolve()


def _backup_default_log(path: Path) -> None:
    if not path.exists() or not _is_default_log_path(path):
        return

    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    backup_path = BACKUP_DIR / f"logs_{datetime.now():%Y%m%d_%H%M%S_%f}.xlsx"
    shutil.copy2(path, backup_path)

    backups = sorted(BACKUP_DIR.glob("logs_*.xlsx"), reverse=True)
    for stale_backup in backups[BACKUP_LIMIT:]:
        stale_backup.unlink()


def log_records(xlsx_path: str | Path, records) -> None:
    records = list(records)
    if not records:
        return
    path = Path(xlsx_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        _backup_default_log(path)
        wb = load_workbook(path)
        ws = wb.active
    else:
        wb = Workbook()
        ws = wb.active
        ws.title = "logs"
        ws.append(HEADERS)
    _migrate_header(ws)
    for record in records:
        ws.append([record.get(k) for k in _FIELD_ORDER])
    wb.save(path)


def log_record(xlsx_path: str | Path, record: dict) -> None:
    """Append one record, retained for existing callers."""
    log_records(xlsx_path, [record])


def log_last_row(xlsx_path: str | Path) -> int:
    """Return the last occupied worksheet row, or the header row if no log exists."""
    path = Path(xlsx_path)
    if not path.exists():
        return 1
    wb = load_workbook(path, read_only=True)
    try:
        return wb.active.max_row
    finally:
        wb.close()
