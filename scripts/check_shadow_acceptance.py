"""Read-only seven-day shadow-run acceptance checker."""

from datetime import datetime, timedelta
from pathlib import Path
import re

import yaml


ROOT = Path(__file__).resolve().parents[1]
_FIELDS = ("结果", "运行模式", "影子运行证据", "开始时间", "结束时间")
_FIELD_PREFIXES = tuple(f"{field}:" for field in _FIELDS)
_FIELD_PATTERN = re.compile(r"^(结果|运行模式|影子运行证据|开始时间|结束时间): (.*)$")
_TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


def _parse_time(value: str):
    try:
        parsed = datetime.strptime(value, _TIME_FORMAT)
    except ValueError:
        return None
    return parsed if parsed.strftime(_TIME_FORMAT) == value else None


def _valid_start_date(path: Path):
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError):
        return None

    fields = {}
    for line in lines:
        if not line.startswith(_FIELD_PREFIXES):
            continue
        match = _FIELD_PATTERN.fullmatch(line)
        if match is None:
            return None
        field, value = match.groups()
        if field in fields:
            return None
        fields[field] = value

    if set(fields) != set(_FIELDS):
        return None
    if (
        fields["结果"] != "完成"
        or fields["运行模式"] != "browser"
        or fields["影子运行证据"] != "true"
    ):
        return None

    started_at = _parse_time(fields["开始时间"])
    ended_at = _parse_time(fields["结束时间"])
    if started_at is None or ended_at is None or ended_at <= started_at:
        return None
    return started_at.date()


def _config_errors(config: dict) -> list[str]:
    agent = config.get("agent") if type(config) is dict else None
    send = config.get("send") if type(config) is dict else None
    agent = agent if type(agent) is dict else {}
    send = send if type(send) is dict else {}

    errors = []
    if agent.get("enabled") is not True:
        errors.append("agent.enabled 必须为 true")
    if agent.get("mode") != "shadow":
        errors.append("agent.mode 必须为 shadow")
    if send.get("auto_send") is not False:
        errors.append("send.auto_send 必须为 false")
    return errors


def evaluate(history_dir: str | Path, config: dict) -> dict:
    """Evaluate redacted Markdown run reports without changing local state."""
    history_path = Path(history_dir)
    valid_dates = set()
    invalid_count = 0

    if history_path.is_dir():
        for path in history_path.glob("*.md"):
            if not path.is_file():
                continue
            started_date = _valid_start_date(path)
            if started_date is None:
                invalid_count += 1
            else:
                valid_dates.add(started_date)

    dates = sorted(valid_dates)
    streak_days = 0
    missing_dates = []
    if dates:
        latest_date = dates[-1]
        cursor = latest_date
        while cursor in valid_dates:
            streak_days += 1
            cursor -= timedelta(days=1)
        missing_dates = [
            day.isoformat()
            for offset in range(6, -1, -1)
            if (day := latest_date - timedelta(days=offset)) not in valid_dates
        ]

    config_errors = _config_errors(config)
    return {
        "passed": streak_days >= 7 and invalid_count == 0 and not config_errors,
        "dates": [day.isoformat() for day in dates],
        "streak_days": streak_days,
        "missing_dates": missing_dates,
        "invalid_count": invalid_count,
        "config_errors": config_errors,
    }


def _load_config(path: Path) -> dict:
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError):
        return {}


def main() -> int:
    result = evaluate(ROOT / "data" / "run_history", _load_config(ROOT / "config.yaml"))
    print("验收检查:", "通过" if result["passed"] else "未通过")
    print("已覆盖日期:", ", ".join(result["dates"]) or "无")
    print("连续天数:", result["streak_days"])
    print("缺少日期:", ", ".join(result["missing_dates"]) or "无")
    print("异常或格式无效日报:", result["invalid_count"])
    print("配置检查:", "通过" if not result["config_errors"] else "；".join(result["config_errors"]))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
