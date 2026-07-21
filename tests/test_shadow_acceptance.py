from datetime import datetime, timedelta

import pytest

from scripts import check_shadow_acceptance


def valid_config():
    return {
        "agent": {"enabled": True, "mode": "shadow"},
        "send": {"auto_send": False},
    }


def write_report(history_dir, name, started_at, *, result="完成", mode="browser", shadow_evidence="true", ended_at=None):
    ended_at = ended_at or started_at + timedelta(minutes=1)
    history_dir.mkdir(parents=True, exist_ok=True)
    (history_dir / name).write_text(
        "\n".join(
            [
                f"结果: {result}",
                f"运行模式: {mode}",
                f"影子运行证据: {shadow_evidence}",
                f"开始时间: {started_at:%Y-%m-%d %H:%M:%S}",
                f"结束时间: {ended_at:%Y-%m-%d %H:%M:%S}",
            ]
        ),
        encoding="utf-8",
    )


def write_seven_day_history(history_dir):
    first_day = datetime(2026, 7, 14, 9, 0, 0)
    for offset in range(7):
        started_at = first_day + timedelta(days=offset)
        write_report(history_dir, f"report-{offset}.md", started_at)


def test_evaluate_passes_with_seven_consecutive_shadow_days(tmp_path):
    history_dir = tmp_path / "run_history"
    write_seven_day_history(history_dir)

    result = check_shadow_acceptance.evaluate(history_dir, valid_config())

    assert result == {
        "passed": True,
        "dates": [
            "2026-07-14",
            "2026-07-15",
            "2026-07-16",
            "2026-07-17",
            "2026-07-18",
            "2026-07-19",
            "2026-07-20",
        ],
        "streak_days": 7,
        "missing_dates": [],
        "invalid_count": 0,
        "config_errors": [],
    }


def test_evaluate_counts_duplicate_runs_on_one_date_once(tmp_path):
    history_dir = tmp_path / "run_history"
    write_seven_day_history(history_dir)
    write_report(history_dir, "duplicate.md", datetime(2026, 7, 20, 15, 0, 0))

    result = check_shadow_acceptance.evaluate(history_dir, valid_config())

    assert result["passed"] is True
    assert result["streak_days"] == 7
    assert result["dates"].count("2026-07-20") == 1
    assert result["invalid_count"] == 0


@pytest.mark.parametrize("kwargs", [{"mode": "api"}, {"shadow_evidence": "false"}])
def test_evaluate_rejects_reports_without_browser_shadow_evidence(tmp_path, kwargs):
    history_dir = tmp_path / "run_history"
    write_seven_day_history(history_dir)
    write_report(history_dir, "unsafe.md", datetime(2026, 7, 20, 15, 0, 0), **kwargs)

    result = check_shadow_acceptance.evaluate(history_dir, valid_config())

    assert result["passed"] is False
    assert result["invalid_count"] == 1


def test_evaluate_fails_with_seven_valid_days_and_an_abnormal_report(tmp_path):
    history_dir = tmp_path / "run_history"
    write_seven_day_history(history_dir)
    write_report(history_dir, "abnormal.md", datetime(2026, 7, 20, 15, 0, 0), result="异常")

    result = check_shadow_acceptance.evaluate(history_dir, valid_config())

    assert result["passed"] is False
    assert result["streak_days"] == 7
    assert result["invalid_count"] == 1


def test_evaluate_reports_a_missing_date_in_the_recent_window(tmp_path):
    history_dir = tmp_path / "run_history"
    first_day = datetime(2026, 7, 14, 9, 0, 0)
    for offset in (0, 1, 2, 4, 5, 6):
        write_report(history_dir, f"report-{offset}.md", first_day + timedelta(days=offset))

    result = check_shadow_acceptance.evaluate(history_dir, valid_config())

    assert result["passed"] is False
    assert result["streak_days"] == 3
    assert result["missing_dates"] == ["2026-07-17"]


def test_evaluate_counts_exception_report_as_invalid(tmp_path):
    history_dir = tmp_path / "run_history"
    first_day = datetime(2026, 7, 14, 9, 0, 0)
    for offset in range(6):
        write_report(history_dir, f"report-{offset}.md", first_day + timedelta(days=offset))
    write_report(history_dir, "exception.md", first_day + timedelta(days=6), result="异常")

    result = check_shadow_acceptance.evaluate(history_dir, valid_config())

    assert result["passed"] is False
    assert result["invalid_count"] == 1
    assert result["missing_dates"] == ["2026-07-13"]


def test_evaluate_rejects_report_ending_before_it_starts(tmp_path):
    history_dir = tmp_path / "run_history"
    started_at = datetime(2026, 7, 20, 9, 0, 0)
    write_report(
        history_dir,
        "invalid-time-order.md",
        started_at,
        ended_at=started_at - timedelta(seconds=1),
    )

    result = check_shadow_acceptance.evaluate(history_dir, valid_config())

    assert result["passed"] is False
    assert result["dates"] == []
    assert result["invalid_count"] == 1


@pytest.mark.parametrize(
    "content",
    [
        "结果: 完成\n运行模式: browser\n开始时间: 2026-07-20 09:00:00\n",
        "结果: 完成\n运行模式: browser\n开始时间: 2026-7-20 09:00:00\n结束时间: 2026-07-20 09:01:00\n",
        "结果: 完成\n运行模式: browser\n开始时间: 2026-07-20 09:00:00\n结束时间: 2026-07-20 09:01:00\n结果: 完成\n",
    ],
)
def test_evaluate_rejects_reports_with_invalid_fixed_fields(tmp_path, content):
    history_dir = tmp_path / "run_history"
    history_dir.mkdir()
    (history_dir / "invalid.md").write_text(content, encoding="utf-8")

    result = check_shadow_acceptance.evaluate(history_dir, valid_config())

    assert result["passed"] is False
    assert result["dates"] == []
    assert result["invalid_count"] == 1


@pytest.mark.parametrize(
    ("config", "expected_error"),
    [
        ({"agent": {"enabled": False, "mode": "shadow"}, "send": {"auto_send": False}}, "agent.enabled"),
        ({"agent": {"enabled": True, "mode": "manual"}, "send": {"auto_send": False}}, "agent.mode"),
        ({"agent": {"enabled": True, "mode": "shadow"}, "send": {"auto_send": True}}, "send.auto_send"),
    ],
)
def test_evaluate_fails_when_a_required_shadow_config_value_is_wrong(tmp_path, config, expected_error):
    history_dir = tmp_path / "run_history"
    write_seven_day_history(history_dir)

    result = check_shadow_acceptance.evaluate(history_dir, config)

    assert result["passed"] is False
    assert any(expected_error in error for error in result["config_errors"])


def test_main_returns_zero_for_passing_history_and_one_otherwise(tmp_path, monkeypatch, capsys):
    root = tmp_path / "project"
    history_dir = root / "data" / "run_history"
    write_seven_day_history(history_dir)
    (root / "config.yaml").write_text(
        "agent:\n  enabled: true\n  mode: shadow\nsend:\n  auto_send: false\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(check_shadow_acceptance, "ROOT", root)

    assert check_shadow_acceptance.main() == 0
    assert "通过" in capsys.readouterr().out

    (history_dir / "report-6.md").unlink()

    assert check_shadow_acceptance.main() == 1
    assert "未通过" in capsys.readouterr().out
