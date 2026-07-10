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


def generate_report(n: int = 50, do_translate: bool = True,
                    log_xlsx: str = LOG_XLSX, out_md: str = OUT_MD,
                    start_row: int | None = None) -> dict:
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
    col = {name: header.index(name) + 1 for name in
           ["店铺名", "会话ID", "客户消息", "客户消息(中文)", "订单号", "订单状态",
            "AI生成回复", "AI生成回复(中文)", "状态", "是否已发送"]}
    first_row = max(2, start_row) if start_row is not None else max(2, ws.max_row - n + 1)
    if first_row > ws.max_row:
        return result

    if do_translate:
        try:
            ds = load_config("config.yaml")["deepseek"]
            cache = {}
            for row in range(first_row, ws.max_row + 1):
                for src, dst in _PAIRS:
                    text = ws.cell(row=row, column=col[src]).value
                    existing = ws.cell(row=row, column=col[dst]).value
                    if not text or (existing and str(existing).strip()):
                        continue
                    text = str(text)
                    if text not in cache:
                        try:
                            cache[text] = ai_reply.translate_text(text, ds)
                        except Exception as exc:
                            cache[text] = ""
                            result["translation_failures"] += 1
                            result["errors"].append(f"translation failed: {exc}")
                    if cache[text]:
                        ws.cell(row=row, column=col[dst], value=cache[text])
                        result["translated"] += 1
            wb.save(path)
        except Exception as exc:
            result["errors"].append(f"translation setup failed: {exc}")

    def cell(r, name):
        return r[col[name] - 1]

    rows = list(ws.iter_rows(min_row=first_row, values_only=True))
    sent = [r for r in rows if cell(r, "是否已发送") in (True, 1, "True")]
    other = [r for r in rows if cell(r, "是否已发送") not in (True, 1, "True")]

    L = ["# 发送结果报告", "",
         "生成时间: %s" % datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
         "统计范围: 最近 %d 行  |  已发送 %d 条  |  未发送 %d 条" % (len(rows), len(sent), len(other)),
         "", "---", "## 已发送 (%d 条) — 核对回复是否得体" % len(sent)]
    for i, r in enumerate(sent, 1):
        L += ["", "### %d. %s  会话 %s" % (i, cell(r, "店铺名"), str(cell(r, "会话ID"))[:8]),
              "- **订单**: %s  状态: %s" % (cell(r, "订单号"), cell(r, "订单状态")),
              "- **客户**(原): %s" % (cell(r, "客户消息") or ""),
              "- **客户**(中): %s" % (cell(r, "客户消息(中文)") or ""),
              "- **回复**(原): %s" % (cell(r, "AI生成回复") or ""),
              "- **回复**(中): %s" % (cell(r, "AI生成回复(中文)") or "")]
    L += ["", "---", "## 未发送 (%d 条) — 核对分流是否正确" % len(other)]
    for r in other:
        L.append("- [%s] %s | 客户: %s" % (str(cell(r, "状态"))[:30], cell(r, "店铺名"),
                                          str(cell(r, "客户消息"))[:40]))

    os.makedirs(os.path.dirname(out_md) or ".", exist_ok=True)
    io.open(out_md, "w", encoding="utf-8").write("\n".join(L))
    result["path"] = str(out_md)
    result["rows"] = len(rows)
    return result
