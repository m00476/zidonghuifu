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

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core.report import generate_report


def main():
    n = 50
    do_translate = "--no-translate" not in sys.argv
    for a in sys.argv[1:]:
        if a.isdigit():
            n = int(a)
    load_dotenv(ROOT / ".env")
    result = generate_report(
        n=n,
        do_translate=do_translate,
        log_xlsx=ROOT / "data" / "logs.xlsx",
        out_md=ROOT / "data" / "发送报告.md",
        config_path=ROOT / "config.yaml",
    )
    print(
        "报告结果: "
        f"path={result['path']}, "
        f"rows={result['rows']}, "
        f"translated={result['translated']}, "
        f"translation_failures={result['translation_failures']}"
    )
    for error in result["errors"]:
        print(f"报告错误: {error}")


if __name__ == "__main__":
    main()
