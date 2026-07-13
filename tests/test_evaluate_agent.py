from pathlib import Path

import pytest
from openpyxl import Workbook, load_workbook

from core.logger import HEADERS
from scripts.evaluate_agent import evaluate


class FakeAssistant:
    def decide(self, message, tools):
        class Decision:
            intent = "logistics"
            confidence = 0.9
            reply = "draft"
            reason = "tracking"
            action = "manual_review"

        class Result:
            decision = Decision()
            tools_called = ("get_order",)
            error_category = None
            latency_ms = 2

        return Result()


def _history(path: Path, rows: int = 2) -> Path:
    wb = Workbook()
    ws = wb.active
    ws.append(HEADERS)
    for index in range(rows):
        row = [None] * len(HEADERS)
        row[0] = "time"
        row[1] = "shop"
        row[2] = f"conversation-{index}"
        row[3] = "where is my order"
        row[5] = f"order-{index}"
        row[6] = "shipped"
        row[7] = "in transit"
        ws.append(row)
    wb.save(path)
    return path


def test_evaluate_writes_new_workbook_without_modifying_source(tmp_path):
    source = _history(tmp_path / "logs.xlsx", rows=3)
    before = source.read_bytes()

    result = evaluate(source, output_dir=tmp_path / "output", limit=2, assistant=FakeAssistant())

    assert source.read_bytes() == before
    assert result["evaluated"] == 2
    assert result["succeeded"] == 2
    assert result["failed"] == 0
    assert result["output"].exists()
    ws = load_workbook(result["output"]).active
    assert ws.max_row == 3
    assert "Agent意图" in [cell.value for cell in ws[1]]


def test_evaluate_rejects_non_positive_limit(tmp_path):
    with pytest.raises(ValueError, match="limit"):
        evaluate(_history(tmp_path / "logs.xlsx"), output_dir=tmp_path, limit=0, assistant=FakeAssistant())
