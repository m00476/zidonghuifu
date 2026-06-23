"""手动生成发送结果报告(data/发送报告.md), 自动补中文翻译。

用法(仓库根目录):
  python scripts/make_report.py            # 最近 50 行
  python scripts/make_report.py 20          # 最近 20 行
  python scripts/make_report.py 50 --no-translate   # 不翻译

注: 正常跑完主程序(python main.py --api)会自动生成本报告, 一般无需手动运行。
"""
import sys
from pathlib import Path

from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from core.report import generate_report


def main():
    n = 50
    do_translate = "--no-translate" not in sys.argv
    for a in sys.argv[1:]:
        if a.isdigit():
            n = int(a)
    load_dotenv()
    out = generate_report(n=n, do_translate=do_translate)
    if out:
        print(f"报告已生成: {out}")
    else:
        print("未找到 data/logs.xlsx, 先运行一次主程序。")


if __name__ == "__main__":
    main()
