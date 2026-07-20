"""把 data/logs.xlsx 最近 N 行整理成可读 Markdown 报告(复盘核对用)。

生成时自动为纳入报告的行补中文翻译(中文列空才翻, 相同文本缓存, 写回日志),
因此报告带中文。需要有效 DeepSeek key; 翻译失败/无 key 时该格留空, 仍出报告。
"""
import datetime
import io
import os
from pathlib import Path

from openpyxl import load_workbook

from core.config_loader import load_config
from core import ai_reply
from core.logger import _migrate_header

LOG_XLSX = "data/logs.xlsx"
OUT_MD = "data/发送报告.md"

_PAIRS = [("客户消息", "客户消息(中文)"), ("AI生成回复", "AI生成回复(中文)")]

_AGENT_REPORT_FIELDS = [
    ("Agent意图", "意图", None),
    ("Agent置信度", "置信度", None),
    ("Agent工具", "工具", None),
    ("Agent原因", "原因", 500),
    ("Agent草稿", "草稿", None),
    ("人工结果", "人工结果", None),
    ("Agent耗时(ms)", "耗时", None),
    ("Agent模型", "模型", None),
]

_AGENT_REVIEW_OUTCOMES = ("采用", "修改后采用", "未采用")


def _markdown_value(value, limit: int | None = None) -> str:
    text = "" if value is None else str(value)
    text = text.replace("\r\n", " ").replace("\r", " ").replace("\n", " ")
    return text[:limit] if limit is not None else text


def _agent_review_summary(rows, review_column: int, intent_column: int) -> tuple[int, dict[str, int]]:
    """Return the assisted-row count and exact manual-review outcome counts."""
    counts = {outcome: 0 for outcome in _AGENT_REVIEW_OUTCOMES}
    assisted_rows = 0
    for row in rows:
        if not _agent_intent(row[intent_column - 1]):
            continue
        assisted_rows += 1
        review_result = row[review_column - 1]
        if review_result in counts:
            counts[review_result] += 1
    return assisted_rows, counts


def _agent_intent(value) -> str:
    return "" if value is None else str(value).strip()


def _agent_review_by_intent(rows, review_column: int, intent_column: int) -> dict[str, dict[str, int]]:
    """Group Agent-assisted rows by intent and count exact manual-review outcomes."""
    grouped = {}
    for row in rows:
        intent = _agent_intent(row[intent_column - 1])
        if not intent:
            continue
        summary = grouped.setdefault(intent, {
            "assisted": 0,
            **{outcome: 0 for outcome in _AGENT_REVIEW_OUTCOMES},
        })
        summary["assisted"] += 1
        review_result = row[review_column - 1]
        if review_result in _AGENT_REVIEW_OUTCOMES:
            summary[review_result] += 1
    return grouped


def generate_report(n: int = 50, do_translate: bool = True,
                    log_xlsx: str = LOG_XLSX, out_md: str = OUT_MD,
                    start_row: int | None = None,
                    config_path: str = "config.yaml") -> dict:
    """Generate a report for the latest ``n`` rows or rows from ``start_row``."""
    result = {
        "path": None,
        "rows": 0,
        "translated": 0,
        "translation_failures": 0,
        "errors": [],
    }
    path = Path(log_xlsx)
    if not path.exists():
        return result
    wb = load_workbook(path)
    ws = wb.active
    _migrate_header(ws)
    header = [c.value for c in ws[1]]
    required_headers = [
        "店铺名", "会话ID", "客户消息", "客户消息(中文)", "订单号", "订单状态",
        "AI生成回复", "AI生成回复(中文)", "状态", "是否已发送",
    ] + [agent_header for agent_header, _, _ in _AGENT_REPORT_FIELDS]
    col = {name: header.index(name) + 1 for name in required_headers}
    first_row = max(2, start_row) if start_row is not None else max(2, ws.max_row - n + 1)
    if first_row > ws.max_row:
        return result

    if do_translate:
        pending_cells = []
        for row in range(first_row, ws.max_row + 1):
            for src, dst in _PAIRS:
                text = ws.cell(row=row, column=col[src]).value
                existing = ws.cell(row=row, column=col[dst]).value
                if text and not (existing and str(existing).strip()):
                    pending_cells.append((row, dst, str(text)))

        try:
            ds = load_config(config_path)["deepseek"]
        except Exception:
            result["translation_failures"] = len(pending_cells)
            if pending_cells:
                result["errors"].append("translation setup failed")
        else:
            cache = {}
            for row, dst, text in pending_cells:
                if text not in cache:
                    try:
                        cache[text] = ai_reply.translate_text(text, ds)
                    except Exception:
                        cache[text] = None
                if cache[text]:
                    ws.cell(row=row, column=col[dst], value=cache[text])
                    result["translated"] += 1
                else:
                    result["translation_failures"] += 1
                    if "translation failed" not in result["errors"]:
                        result["errors"].append("translation failed")
            wb.save(path)

    def cell(r, name):
        return r[col[name] - 1]

    def agent_lines(r):
        if not any(cell(r, header) not in (None, "") for header, _, _ in _AGENT_REPORT_FIELDS):
            return []
        lines = ["- **Agent判断**"]
        for header, label, limit in _AGENT_REPORT_FIELDS:
            lines.append("  - %s: %s" % (label, _markdown_value(cell(r, header), limit)))
        return lines

    rows = list(ws.iter_rows(min_row=first_row, values_only=True))
    sent = [r for r in rows if cell(r, "是否已发送") in (True, 1, "True")]
    other = [r for r in rows if cell(r, "是否已发送") not in (True, 1, "True")]
    assisted_rows, review_counts = _agent_review_summary(
        rows, col["人工结果"], col["Agent意图"],
    )
    review_by_intent = _agent_review_by_intent(
        rows, col["人工结果"], col["Agent意图"],
    )

    L = ["# 发送结果报告", "",
         "生成时间: %s" % datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
         "统计范围: 最近 %d 行  |  已发送 %d 条  |  未发送 %d 条" % (len(rows), len(sent), len(other)),
         ""]
    if assisted_rows:
        L += ["---", "## Agent 审核统计",
              "- Agent 协助记录: %d 条" % assisted_rows,
              "- 采用: %d" % review_counts["采用"],
              "- 修改后采用: %d" % review_counts["修改后采用"],
              "- 未采用: %d" % review_counts["未采用"],
              "", "## Agent 意图审核统计",
              "| 意图 | 协助记录 | 采用 | 修改后采用 | 未采用 | 采纳率 |",
              "| --- | ---: | ---: | ---: | ---: | ---: |"]
        for intent in sorted(review_by_intent):
            summary = review_by_intent[intent]
            valid_outcomes = sum(summary[outcome] for outcome in _AGENT_REVIEW_OUTCOMES)
            adoption_rate = "-" if not valid_outcomes else "%.1f%%" % (
                (summary["采用"] + summary["修改后采用"]) / valid_outcomes * 100,
            )
            L.append("| %s | %d | %d | %d | %d | %s |" % (
                _markdown_value(intent).replace("|", "\\|"),
                summary["assisted"],
                summary["采用"],
                summary["修改后采用"],
                summary["未采用"],
                adoption_rate,
            ))
        L += [
              ""]
    L += ["---", "## 已发送 (%d 条) — 核对回复是否得体" % len(sent)]
    for i, r in enumerate(sent, 1):
        L += ["", "### %d. %s  会话 %s" % (i, cell(r, "店铺名"), str(cell(r, "会话ID"))[:8]),
              "- **订单**: %s  状态: %s" % (cell(r, "订单号"), cell(r, "订单状态")),
              "- **客户**(原): %s" % (cell(r, "客户消息") or ""),
              "- **客户**(中): %s" % (cell(r, "客户消息(中文)") or ""),
              "- **回复**(原): %s" % (cell(r, "AI生成回复") or ""),
              "- **回复**(中): %s" % (cell(r, "AI生成回复(中文)") or "")]
        L += agent_lines(r)
    L += ["", "---", "## 未发送 (%d 条) — 核对分流是否正确" % len(other)]
    for r in other:
        L.append("- [%s] %s | 客户: %s" % (str(cell(r, "状态"))[:30], cell(r, "店铺名"),
                                          str(cell(r, "客户消息"))[:40]))
        L += agent_lines(r)

    out_path = Path(out_md)
    os.makedirs(out_path.parent or ".", exist_ok=True)
    io.open(out_path, "w", encoding="utf-8").write("\n".join(L))
    result["path"] = str(out_path)
    result["rows"] = len(rows)
    return result
