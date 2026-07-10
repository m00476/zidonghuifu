"""复盘辅助: 给 data/logs.xlsx 的"客户消息"和"AI生成回复"补中文翻译列。

只翻译尚未填写中文的行; 相同文本(如固定话术)只翻一次(缓存), 省 API 调用。
用法(仓库根目录):
  python scripts/translate_logs.py        # 翻译全部未翻译的行
  python scripts/translate_logs.py 8       # 只翻译最近 8 行(其余不动)
"""
import sys
from pathlib import Path

from dotenv import load_dotenv
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core.config_loader import load_config
from core import ai_reply
from core.logger import _migrate_header

LOG_XLSX = "data/logs.xlsx"

# (源文本列名, 中文译文列名)
PAIRS = [("客户消息", "客户消息(中文)"), ("AI生成回复", "AI生成回复(中文)")]


def main():
    load_dotenv(ROOT / ".env")
    cfg = load_config(ROOT / "config.yaml")
    ds = cfg["deepseek"]

    path = ROOT / LOG_XLSX
    if not path.exists():
        print(f"未找到 {LOG_XLSX}"); return
    wb = load_workbook(path)
    ws = wb.active
    _migrate_header(ws)   # 旧版(无中文列)文件先升级表头

    header = [c.value for c in ws[1]]
    col = {name: i + 1 for i, name in enumerate(header)}   # 列名 -> 1-based 列号
    for src, dst in PAIRS:
        if src not in col or dst not in col:
            print(f"表头缺少列: {src} / {dst}(请先用新版跑一次, 会自动加列)"); return

    # 可选: 只翻译最近 N 行
    start_row = 2
    if len(sys.argv) > 1:
        try:
            n = int(sys.argv[1])
            start_row = max(2, ws.max_row - n + 1)
            print(f"只翻译最近 {n} 行(第 {start_row}~{ws.max_row} 行)")
        except ValueError:
            print(f"参数无效: {sys.argv[1]}, 将翻译全部")

    cache: dict[str, str] = {}
    filled = 0
    calls = 0
    failures = 0
    errors: set[str] = set()
    for row in range(start_row, ws.max_row + 1):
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
                except Exception:
                    cache[text] = ""
            if cache[text]:
                ws.cell(row=row, column=col[dst], value=cache[text])
                filled += 1
            else:
                failures += 1
                errors.add("translation failed")
        if row % 20 == 0:
            wb.save(path)   # 周期性保存, 防中断丢失
    wb.save(path)
    print(f"完成: 填充 {filled} 个译文, 实际调用翻译 {calls} 次, 翻译失败 {failures} 个。")
    for error in sorted(errors):
        print(f"翻译错误: {error}")


if __name__ == "__main__":
    main()
