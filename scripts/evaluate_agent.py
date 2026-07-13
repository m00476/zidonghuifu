"""Run the read-only Agent against historical logs without sending messages."""

import argparse
import sys
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook, load_workbook

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.agent_assistant import AgentAssistant
from core.agent_client import AgentClient
from core.agent_tools import AgentTools
from core.config_loader import load_config
from core.logger import HEADERS


EVALUATION_HEADERS = [
    "Agent意图", "Agent置信度", "Agent工具", "Agent原因", "Agent草稿",
    "Agent动作", "Agent错误分类", "Agent耗时(ms)", "人工审核结果",
]


def _row_mapping(headers, row):
    return {header: row[index] if index < len(row) else None for index, header in enumerate(headers)}


def _result_values(result):
    decision = getattr(result, "decision", None)
    return [
        getattr(decision, "intent", None),
        getattr(decision, "confidence", None),
        ",".join(getattr(result, "tools_called", ()) or ()),
        getattr(decision, "reason", None),
        getattr(decision, "reply", None),
        getattr(decision, "action", None),
        getattr(result, "error_category", None),
        getattr(result, "latency_ms", None),
        None,
    ]


def evaluate(source, output_dir, limit: int, assistant):
    """Evaluate at most ``limit`` source rows and write a new workbook."""
    if type(limit) is not int or limit <= 0:
        raise ValueError("limit must be a positive integer")
    source = Path(source)
    output_dir = Path(output_dir)
    wb = load_workbook(source, read_only=True, data_only=True)
    try:
        ws = wb.active
        headers = [cell.value for cell in ws[1]]
        rows = list(ws.iter_rows(min_row=2, values_only=True))[:limit]
    finally:
        wb.close()

    output_dir.mkdir(parents=True, exist_ok=True)
    output = output_dir / f"agent_evaluation_{datetime.now():%Y%m%d_%H%M%S}.xlsx"
    out_wb = Workbook()
    out_ws = out_wb.active
    out_ws.title = "agent_evaluation"
    out_ws.append(headers + EVALUATION_HEADERS)
    succeeded = failed = 0
    for row in rows:
        record = _row_mapping(headers, row)
        order = {
            "order_id": record.get("订单号"),
            "status": record.get("订单状态"),
            "logistics": record.get("物流状态"),
            "products": [],
            "orders": [],
        }
        message = record.get("客户消息")
        try:
            result = assistant.decide(str(message or ""), AgentTools([], order))
            values = _result_values(result)
            succeeded += int(getattr(result, "error_category", None) is None)
            failed += int(getattr(result, "error_category", None) is not None)
        except Exception:
            values = [None, None, "", None, None, None, "evaluation_error", None, None]
            failed += 1
        out_ws.append(list(row) + values)
    out_wb.save(output)
    return {"evaluated": len(rows), "succeeded": succeeded, "failed": failed, "output": output}


def main():
    parser = argparse.ArgumentParser(description="Offline Agent evaluation; never sends messages.")
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--source", type=Path, default=ROOT / "data" / "logs.xlsx")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "data" / "agent_evaluations")
    args = parser.parse_args()
    config = load_config(ROOT / "config.yaml")
    result = evaluate(args.source, args.output_dir, args.limit, AgentAssistant(AgentClient(config["deepseek"]), config))
    print(f"evaluated={result['evaluated']} succeeded={result['succeeded']} failed={result['failed']} output={result['output']}")


if __name__ == "__main__":
    main()
