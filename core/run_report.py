"""Render a local, privacy-safe summary for one program run."""
from pathlib import Path


def _count(source: dict, key: str, default: int | str = 0) -> int | str:
    value = source.get(key, default)
    return value if isinstance(value, (int, float)) else default


def _agent_value(report_result: dict, key: str) -> str:
    value = report_result.get(key)
    return "-" if value is None else str(value)


def write_run_report(path: str | Path, *, status: str, mode: str,
                     started_at: str, ended_at: str, summary: dict | None,
                     report_result: dict | None,
                     shadow_evidence: bool = False) -> Path:
    """Write a controlled Markdown summary without exposing run input or errors."""
    summary = summary or {}
    report_result = report_result or {}
    errors = report_result.get("errors") or summary.get("errors") or []
    error_summary = "运行中出现错误，请查看本地运行日志。" if errors else "-"

    lines = [
        "# 运行日报",
        "",
        f"结果: {status}",
        f"运行模式: {mode}",
        f"影子运行证据: {'true' if shadow_evidence else 'false'}",
        f"开始时间: {started_at}",
        f"结束时间: {ended_at}",
        "",
        "## 运行统计",
        f"处理会话数: {_count(summary, 'processed')}",
        f"已发送数: {_count(summary, 'sent')}",
        f"风险会话数: {_count(summary, 'risk')}",
        f"报告记录数: {_count(report_result, 'rows')}",
        f"翻译失败数: {_count(report_result, 'translation_failures')}",
        f"Agent 协助数: {_agent_value(report_result, 'agent_assisted')}",
        f"人工采纳率: {_agent_value(report_result, 'agent_adoption_rate')}",
        "",
        "## 人工处理",
        f"错误摘要: {error_summary}",
    ]

    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out_path
