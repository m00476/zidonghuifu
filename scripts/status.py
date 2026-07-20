"""Print a privacy-safe status summary from the latest run report."""
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REPORT = ROOT / "data" / "运行日报.md"
_ALLOWED_FIELDS = (
    "结果:",
    "运行模式:",
    "结束时间:",
    "处理会话数:",
    "风险会话数:",
    "错误摘要:",
)


def main(report_path: str | Path | None = None) -> int:
    """Print only approved fields from one daily report."""
    path = Path(report_path) if report_path is not None else DEFAULT_REPORT
    if not path.is_file():
        print("尚无运行日报")
        return 0

    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith(_ALLOWED_FIELDS):
            print(line)
    return 0


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
