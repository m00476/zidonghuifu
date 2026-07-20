from pathlib import Path

from scripts import status


def test_status_prints_only_selected_daily_report_fields(tmp_path, capsys):
    report = tmp_path / "运行日报.md"
    report.write_text(
        "\n".join(
            [
                "# 运行日报",
                "结果: 完成",
                "运行模式: browser",
                "开始时间: secret-start-time",
                "结束时间: 2026-07-20 10:01:00",
                "处理会话数: 3",
                "已发送数: 2",
                "风险会话数: 1",
                "客户消息: 不应输出",
                "错误摘要: -",
            ]
        ),
        encoding="utf-8",
    )

    assert status.main(report) == 0
    output = capsys.readouterr().out

    assert "结果: 完成" in output
    assert "运行模式: browser" in output
    assert "结束时间: 2026-07-20 10:01:00" in output
    assert "处理会话数: 3" in output
    assert "风险会话数: 1" in output
    assert "错误摘要: -" in output
    assert "开始时间" not in output
    assert "已发送数" not in output
    assert "客户消息" not in output
    assert "secret-start-time" not in output


def test_status_prints_missing_report_message(tmp_path, capsys):
    assert status.main(tmp_path / "missing.md") == 0
    assert capsys.readouterr().out == "尚无运行日报\n"
