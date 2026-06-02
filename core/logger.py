from pathlib import Path
from openpyxl import Workbook, load_workbook

HEADERS = ["处理时间", "店铺名", "会话ID", "客户消息", "订单号", "订单状态",
           "物流状态", "AI生成回复", "风险标记", "状态", "是否已发送"]

_FIELD_ORDER = ["time", "shop", "conversation_id", "customer_msg", "order_id",
                "status", "logistics", "ai_reply", "risk", "state", "sent"]

def log_record(xlsx_path: str, record: dict) -> None:
    path = Path(xlsx_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        wb = load_workbook(path)
        ws = wb.active
    else:
        wb = Workbook()
        ws = wb.active
        ws.title = "logs"
        ws.append(HEADERS)
    ws.append([record.get(k) for k in _FIELD_ORDER])
    wb.save(path)
