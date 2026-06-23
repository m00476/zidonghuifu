"""把 data/logs.xlsx 最近 N 行整理成可读的 Markdown 报告(复盘核对用)。

输出到 data/发送报告.md(和日志同目录, 不依赖桌面路径)。
用法(仓库根目录):
  python scripts/make_report.py          # 最近 50 行
  python scripts/make_report.py 20        # 最近 20 行
"""
import datetime
import io
import os
import sys
from pathlib import Path

from openpyxl import load_workbook

LOG_XLSX = "data/logs.xlsx"
OUT_MD = "data/发送报告.md"

# 列序(对齐 logger.HEADERS): 0时间 1店 2会话 3客户 4客户中 5订单 6订单状态
#                            7物流 8回复 9回复中 10风险 11状态 12已发送
C_SHOP, C_CHAT, C_MSG, C_MSG_ZH = 1, 2, 3, 4
C_OID, C_OSTAT, C_REPLY, C_REPLY_ZH, C_STATE, C_SENT = 5, 6, 8, 9, 11, 12


def main():
    n = 50
    if len(sys.argv) > 1:
        try:
            n = int(sys.argv[1])
        except ValueError:
            pass

    path = Path(LOG_XLSX)
    if not path.exists():
        print(f"未找到 {LOG_XLSX}, 先运行一次主程序生成日志。")
        return
    ws = load_workbook(path, read_only=True).active
    rows = [r for r in ws.iter_rows(values_only=True)][1:]   # 去表头
    last = rows[-n:]
    sent = [r for r in last if r[C_SENT] in (True, 1, "True")]
    other = [r for r in last if r[C_SENT] not in (True, 1, "True")]

    L = ["# 发送结果报告", "",
         "生成时间: %s" % datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
         "统计范围: 最近 %d 行  |  已发送 %d 条  |  未发送 %d 条" % (len(last), len(sent), len(other)),
         "", "---", "## 已发送 (%d 条) — 核对回复是否得体" % len(sent)]
    for i, r in enumerate(sent, 1):
        L += ["", "### %d. %s  会话 %s" % (i, r[C_SHOP], str(r[C_CHAT])[:8]),
              "- **订单**: %s  状态: %s" % (r[C_OID], r[C_OSTAT]),
              "- **客户**(原): %s" % (r[C_MSG] or ""),
              "- **客户**(中): %s" % (r[C_MSG_ZH] or ""),
              "- **回复**(原): %s" % (r[C_REPLY] or ""),
              "- **回复**(中): %s" % (r[C_REPLY_ZH] or "")]
    L += ["", "---", "## 未发送 (%d 条) — 核对分流是否正确" % len(other)]
    for r in other:
        L.append("- [%s] %s | 客户: %s" % (str(r[C_STATE])[:30], r[C_SHOP], str(r[C_MSG])[:40]))

    os.makedirs("data", exist_ok=True)
    io.open(OUT_MD, "w", encoding="utf-8").write("\n".join(L))
    print(f"报告已生成: {OUT_MD}  (已发送 {len(sent)}, 未发送 {len(other)})")
    print("提示: 先跑 scripts/translate_logs.py 可让报告带中文翻译。")


if __name__ == "__main__":
    main()
