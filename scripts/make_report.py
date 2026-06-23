"""把 data/logs.xlsx 最近 N 行整理成可读的 Markdown 报告(复盘核对用)。

生成时会自动为纳入报告的行补中文翻译(中文列为空才翻, 相同文本缓存),
并写回 logs.xlsx, 因此报告一定带中文。需要有效 DeepSeek key。
输出到 data/发送报告.md(和日志同目录, 不依赖桌面路径)。

用法(仓库根目录):
  python scripts/make_report.py            # 最近 50 行
  python scripts/make_report.py 20          # 最近 20 行
  python scripts/make_report.py 50 --no-translate   # 不翻译, 只用已有中文
"""
import datetime
import io
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from openpyxl import load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from core.config_loader import load_config
from core import ai_reply
from core.logger import _migrate_header

LOG_XLSX = "data/logs.xlsx"
OUT_MD = "data/发送报告.md"

PAIRS = [("客户消息", "客户消息(中文)"), ("AI生成回复", "AI生成回复(中文)")]


def _col(header, name):
    return header.index(name) + 1   # 1-based


def main():
    n = 50
    do_translate = "--no-translate" not in sys.argv
    for a in sys.argv[1:]:
        if a.isdigit():
            n = int(a)

    path = Path(LOG_XLSX)
    if not path.exists():
        print(f"未找到 {LOG_XLSX}, 先运行一次主程序生成日志。")
        return

    wb = load_workbook(path)
    ws = wb.active
    _migrate_header(ws)
    header = [c.value for c in ws[1]]
    col = {name: _col(header, name) for name in
           ["店铺名", "会话ID", "客户消息", "客户消息(中文)", "订单号", "订单状态",
            "AI生成回复", "AI生成回复(中文)", "状态", "是否已发送"]}

    first_row = max(2, ws.max_row - n + 1)

    # 1) 自动补翻译(只翻纳入报告且中文为空的行)
    if do_translate:
        ds = load_config("config.yaml")["deepseek"]
        cache = {}
        calls = 0
        for row in range(first_row, ws.max_row + 1):
            for src, dst in PAIRS:
                text = ws.cell(row=row, column=col[src]).value
                existing = ws.cell(row=row, column=col[dst]).value
                if not text or (existing and str(existing).strip()):
                    continue
                text = str(text)
                if text not in cache:
                    try:
                        cache[text] = ai_reply.translate_text(text, ds)
                        calls += 1
                    except Exception as e:
                        print(f"第{row}行翻译失败(将留空): {e}")
                        cache[text] = ""
                if cache[text]:
                    ws.cell(row=row, column=col[dst], value=cache[text])
        wb.save(path)
        print(f"翻译: 实际调用 {calls} 次(其余缓存命中)。")

    # 2) 生成报告
    def cell(r, name):
        return r[col[name] - 1]

    rows = [row for row in ws.iter_rows(min_row=first_row, values_only=True)]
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

    os.makedirs("data", exist_ok=True)
    io.open(OUT_MD, "w", encoding="utf-8").write("\n".join(L))
    print(f"报告已生成: {OUT_MD}  (已发送 {len(sent)}, 未发送 {len(other)})")


if __name__ == "__main__":
    load_dotenv()
    main()
