import pytest

from core import run_history
from core.run_history import archive_run_report
from core.run_report import write_run_report


def test_archive_run_report_names_file_with_end_timestamp(tmp_path):
    report_path = tmp_path / "daily-report.md"
    report_path.write_text("# Redacted report\n", encoding="utf-8")

    archived_path = archive_run_report(
        report_path,
        tmp_path / "history",
        "2026-07-20 10:01:02",
    )

    assert archived_path == tmp_path / "history" / "2026-07-20_100102.md"


def test_archive_run_report_uses_incrementing_suffix_for_same_second(tmp_path):
    report_path = tmp_path / "daily-report.md"
    report_path.write_text("# Redacted report\n", encoding="utf-8")
    history_dir = tmp_path / "history"
    ended_at = "2026-07-20 10:01:02"

    first_path = archive_run_report(report_path, history_dir, ended_at)
    second_path = archive_run_report(report_path, history_dir, ended_at)
    third_path = archive_run_report(report_path, history_dir, ended_at)

    assert first_path.name == "2026-07-20_100102.md"
    assert second_path.name == "2026-07-20_100102_2.md"
    assert third_path.name == "2026-07-20_100102_3.md"


def test_archive_run_report_uses_next_suffix_after_creation_race(tmp_path, monkeypatch):
    report_path = tmp_path / "daily-report.md"
    content = "# Redacted report\n"
    report_path.write_text(content, encoding="utf-8")
    history_dir = tmp_path / "history"
    first_candidate = history_dir / "2026-07-20_100102.md"
    original_link = run_history.os.link
    failed_once = False

    def raise_once_for_first_candidate(source, target, *args, **kwargs):
        nonlocal failed_once
        if target == first_candidate and not failed_once:
            failed_once = True
            raise FileExistsError
        return original_link(source, target, *args, **kwargs)

    monkeypatch.setattr(run_history.os, "link", raise_once_for_first_candidate)

    archived_path = archive_run_report(
        report_path,
        history_dir,
        "2026-07-20 10:01:02",
    )

    assert archived_path.name == "2026-07-20_100102_2.md"
    assert archived_path.read_text(encoding="utf-8") == content


def test_archive_run_report_cleans_up_after_temporary_write_failure(
    tmp_path, monkeypatch
):
    report_path = tmp_path / "daily-report.md"
    report_path.write_text("# Redacted report\n", encoding="utf-8")
    history_dir = tmp_path / "history"
    original_fdopen = run_history.os.fdopen

    def fail_write(fd, *args, **kwargs):
        file = original_fdopen(fd, *args, **kwargs)

        class WriteFailure:
            def __enter__(self):
                return self

            def __exit__(self, *exc_info):
                file.close()

            def write(self, content):
                raise OSError("simulated write failure")

            def flush(self):
                file.flush()

            def fileno(self):
                return file.fileno()

        return WriteFailure()

    monkeypatch.setattr(run_history.os, "fdopen", fail_write)

    with pytest.raises(OSError, match="simulated write failure"):
        archive_run_report(report_path, history_dir, "2026-07-20 10:01:02")

    assert not list(history_dir.iterdir())


def test_archive_run_report_preserves_existing_markdown_text(tmp_path):
    report_path = tmp_path / "daily-report.md"
    content = "# Redacted report\n\n- Processed: 3\n- Error summary: -\n"
    report_path.write_text(content, encoding="utf-8")

    archived_path = archive_run_report(
        report_path,
        tmp_path / "history",
        "2026-07-20 10:01:02",
    )

    assert archived_path.read_text(encoding="utf-8") == content


def test_archive_run_report_rejects_non_zero_padded_end_time(tmp_path):
    report_path = tmp_path / "daily-report.md"
    report_path.write_text("# Redacted report\n", encoding="utf-8")

    with pytest.raises(ValueError):
        archive_run_report(
            report_path,
            tmp_path / "history",
            "2026-7-2 1:2:3",
        )


def test_write_run_report_renders_counts_without_sensitive_text(tmp_path):
    path = write_run_report(
        tmp_path / "日报.md",
        status="完成",
        mode="browser",
        started_at="2026-07-20 10:00:00",
        ended_at="2026-07-20 10:01:00",
        summary={"processed": 3, "sent": 0, "risk": 1},
        report_result={
            "rows": 3,
            "translation_failures": 1,
            "errors": ["api_key=secret", "password=hunter2", "order 123456"],
        },
    )

    content = path.read_text(encoding="utf-8")

    assert path == tmp_path / "日报.md"
    assert "结果: 完成" in content
    assert "运行模式: browser" in content
    assert "开始时间: 2026-07-20 10:00:00" in content
    assert "结束时间: 2026-07-20 10:01:00" in content
    assert "处理会话数: 3" in content
    assert "已发送数: 0" in content
    assert "风险会话数: 1" in content
    assert "报告记录数: 3" in content
    assert "翻译失败数: 1" in content
    assert "secret" not in content
    assert "hunter2" not in content
    assert "123456" not in content


def test_write_run_report_uses_dash_when_agent_metrics_are_unavailable(tmp_path):
    path = write_run_report(
        tmp_path / "日报.md",
        status="异常",
        mode="api",
        started_at="2026-07-20 10:00:00",
        ended_at="2026-07-20 10:01:00",
        summary={},
        report_result={},
    )

    content = path.read_text(encoding="utf-8")

    assert "Agent 协助数: -" in content
    assert "人工采纳率: -" in content
    assert "错误摘要: -" in content


def test_write_run_report_renders_explicit_shadow_evidence(tmp_path):
    path = write_run_report(
        tmp_path / "日报.md",
        status="完成",
        mode="browser",
        started_at="2026-07-20 10:00:00",
        ended_at="2026-07-20 10:01:00",
        summary={},
        report_result={},
        shadow_evidence=True,
    )

    assert "影子运行证据: true" in path.read_text(encoding="utf-8")
