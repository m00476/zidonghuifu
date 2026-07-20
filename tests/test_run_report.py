from core.run_report import write_run_report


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
