from openpyxl import Workbook, load_workbook

from core.logger import HEADERS, _FIELD_ORDER, log_record
from core.report import generate_report
from scripts import make_report


def _write_logs(path, records):
    wb = Workbook()
    ws = wb.active
    ws.append(HEADERS)
    for record in records:
        ws.append(record)
    wb.save(path)


def test_generate_report_start_row_excludes_existing_rows(tmp_path):
    logs = tmp_path / "logs.xlsx"
    report = tmp_path / "report.md"
    _write_logs(logs, [
        ["old", "old-shop", "old-id", "old message", None, "old-order", "sent", None,
         "old reply", None, False, "sent", True],
        ["new", "new-shop", "new-id", "new message", None, "new-order", "sent", None,
         "new reply", None, False, "sent", True],
    ])

    result = generate_report(start_row=3, do_translate=False, log_xlsx=logs, out_md=report)

    assert result == {
        "path": str(report),
        "rows": 1,
        "translated": 0,
        "translation_failures": 0,
        "errors": [],
    }
    content = report.read_text(encoding="utf-8")
    assert "new-shop" in content
    assert "old-shop" not in content


def test_generate_report_without_log_returns_empty_result(tmp_path):
    result = generate_report(do_translate=False, log_xlsx=tmp_path / "missing.xlsx",
                             out_md=tmp_path / "report.md")

    assert result == {
        "path": None,
        "rows": 0,
        "translated": 0,
        "translation_failures": 0,
        "errors": [],
    }


def test_manual_report_script_prints_structured_result(monkeypatch, capsys):
    monkeypatch.setattr(make_report, "generate_report", lambda **kwargs: {
        "path": "data/report.md",
        "rows": 3,
        "translated": 2,
        "translation_failures": 1,
        "errors": ["translation failed: timeout"],
    })
    monkeypatch.setattr(make_report.sys, "argv", ["make_report.py", "3", "--no-translate"])

    make_report.main()

    output = capsys.readouterr().out
    assert "data/report.md" in output
    assert "rows=3" in output
    assert "translated=2" in output
    assert "translation_failures=1" in output
    assert "translation failed: timeout" in output
    assert "{'path'" not in output


def test_manual_report_script_reports_missing_log_without_not_found_message(monkeypatch, capsys):
    monkeypatch.setattr(make_report, "generate_report", lambda **kwargs: {
        "path": None,
        "rows": 0,
        "translated": 0,
        "translation_failures": 0,
        "errors": [],
    })
    monkeypatch.setattr(make_report.sys, "argv", ["make_report.py"])

    make_report.main()

    output = capsys.readouterr().out
    assert "not found" not in output.lower()
    assert "rows=0" in output


def test_generate_report_counts_each_untranslated_cell_and_sanitizes_errors(tmp_path, monkeypatch):
    logs = tmp_path / "logs.xlsx"
    report = tmp_path / "report.md"
    _write_logs(logs, [
        ["time", "shop", "id-1", "customer secret", None, "order", "sent", None,
         "reply secret", None, False, "sent", True],
        ["time", "shop", "id-2", "customer secret", None, "order", "sent", None,
         "reply secret", None, False, "sent", True],
    ])
    monkeypatch.setattr("core.report.load_config", lambda path: {"deepseek": {}})

    def fail_translation(text, cfg):
        raise RuntimeError(f"response={text}; api_key=sk-secret")

    monkeypatch.setattr("core.report.ai_reply.translate_text", fail_translation)

    result = generate_report(log_xlsx=logs, out_md=report)

    assert result["translated"] == 0
    assert result["translation_failures"] == 4
    assert result["errors"] == ["translation failed"]


def test_generate_report_includes_limited_agent_audit_without_modifying_excel(tmp_path):
    logs = tmp_path / "logs.xlsx"
    report = tmp_path / "report.md"
    long_reason = "r" * 501
    record = {
        "time": "time", "shop": "shop", "conversation_id": "id-1",
        "customer_msg": "customer", "order_id": "order", "status": "sent",
        "ai_reply": "reply", "sent": True,
        "agent_intent": "查询物流", "agent_confidence": 0.93,
        "agent_tools": "get_tracking", "agent_reason": long_reason,
        "agent_reply": "line one\nline two", "agent_action": "must-not-appear",
        "agent_error_category": "must-not-appear", "agent_latency_ms": 17,
        "agent_model": "deepseek-chat", "agent_review_result": "approved",
    }
    log_record(logs, record)

    result = generate_report(log_xlsx=logs, out_md=report, do_translate=False)

    content = report.read_text(encoding="utf-8")
    assert "Agent判断" in content
    assert "意图: 查询物流" in content
    assert "置信度: 0.93" in content
    assert "工具: get_tracking" in content
    assert "草稿: line one line two" in content
    assert "人工结果: approved" in content
    assert "耗时: 17" in content
    assert "模型: deepseek-chat" in content
    assert long_reason[:500] in content
    assert long_reason not in content
    assert "must-not-appear" not in content
    ws = load_workbook(logs).active
    reason_column = [cell.value for cell in ws[1]].index("Agent原因") + 1
    assert ws.cell(row=2, column=reason_column).value == long_reason


def test_generate_report_counts_exact_agent_review_outcomes(tmp_path):
    logs = tmp_path / "logs.xlsx"
    report = tmp_path / "report.md"
    review_results = ["采用", "修改后采用", "未采用", "待确认"]
    for index, review_result in enumerate(review_results, 1):
        log_record(logs, {
            "time": "time", "shop": "shop", "conversation_id": f"id-{index}",
            "customer_msg": "customer", "order_id": "order", "status": "sent",
            "ai_reply": "reply", "sent": True, "agent_intent": "查询物流",
            "agent_review_result": review_result,
        })

    generate_report(log_xlsx=logs, out_md=report, do_translate=False)

    content = report.read_text(encoding="utf-8")
    review_summary = content.split("## Agent 审核统计", 1)[1].split("---", 1)[0]
    assert "采用: 1" in review_summary
    assert "修改后采用: 1" in review_summary
    assert "未采用: 1" in review_summary
    assert "待确认" not in review_summary


def test_generate_report_groups_agent_review_by_intent(tmp_path):
    logs = tmp_path / "logs.xlsx"
    report = tmp_path / "report.md"
    for index, (intent, review_result) in enumerate([
        ("查询物流", "采用"),
        ("查询物流", "修改后采用"),
        ("查询物流", "未采用"),
        ("取消订单", None),
    ], 1):
        log_record(logs, {
            "time": "time", "shop": "shop", "conversation_id": f"id-{index}",
            "customer_msg": "customer", "order_id": "order", "status": "sent",
            "ai_reply": "reply", "sent": True, "agent_intent": intent,
            "agent_review_result": review_result,
        })

    generate_report(log_xlsx=logs, out_md=report, do_translate=False)

    content = report.read_text(encoding="utf-8")
    assert "## Agent 意图审核统计" in content
    assert "| 意图 | 协助记录 | 采用 | 修改后采用 | 未采用 | 采纳率 |" in content
    assert "| 取消订单 | 1 | 0 | 0 | 0 | - |" in content
    assert "| 查询物流 | 3 | 1 | 1 | 1 | 66.7% |" in content


def test_generate_report_hides_review_summary_without_agent_assistance(tmp_path):
    logs = tmp_path / "logs.xlsx"
    report = tmp_path / "report.md"
    log_record(logs, {
        "time": "time", "shop": "shop", "conversation_id": "id-1",
        "customer_msg": "customer", "order_id": "order", "status": "sent",
        "ai_reply": "reply", "sent": True,
    })

    generate_report(log_xlsx=logs, out_md=report, do_translate=False)

    assert "## Agent 审核统计" not in report.read_text(encoding="utf-8")


def test_generate_report_lists_feedback_reasons_and_low_adoption_intents(tmp_path):
    logs = tmp_path / "logs.xlsx"
    report = tmp_path / "report.md"
    records = [
        ("查询物流", "采用", None),
        ("查询物流", "修改后采用", "信息不准确"),
        ("查询物流", "未采用", "理解错误"),
        ("退款咨询", "未采用", "承诺不合规"),
        ("退款咨询", "待确认", "信息不准确"),
    ]
    for index, (intent, review_result, reason) in enumerate(records, 1):
        log_record(logs, {
            "time": "time", "shop": "shop", "conversation_id": f"id-{index}",
            "customer_msg": "customer", "order_id": "order", "status": "sent",
            "ai_reply": "reply", "sent": True, "agent_intent": intent,
            "agent_review_result": review_result, "agent_review_reason": reason,
        })

    generate_report(log_xlsx=logs, out_md=report, do_translate=False)

    content = report.read_text(encoding="utf-8")
    assert "## Agent 改进建议" in content
    assert "| 原因 | 次数 | 占比 |" in content
    assert "| 信息不准确 | 1 | 33.3% |" in content
    assert "| 理解错误 | 1 | 33.3% |" in content
    assert "| 承诺不合规 | 1 | 33.3% |" in content
    assert "| 查询物流 | 66.7% | 信息不准确 |" in content
    assert "退款咨询 |" not in content.split("## Agent 改进建议", 1)[1]


def test_generate_report_marks_when_no_intent_needs_improvement(tmp_path):
    logs = tmp_path / "logs.xlsx"
    report = tmp_path / "report.md"
    for index in range(1, 4):
        log_record(logs, {
            "time": "time", "shop": "shop", "conversation_id": f"id-{index}",
            "customer_msg": "customer", "order_id": "order", "status": "sent",
            "ai_reply": "reply", "sent": True, "agent_intent": "查询物流",
            "agent_review_result": "采用",
        })

    generate_report(log_xlsx=logs, out_md=report, do_translate=False)

    content = report.read_text(encoding="utf-8")
    improvement_section = content.split("## Agent 改进建议", 1)[1]
    assert "当前没有需要优先改进的意图" in improvement_section
    assert "| 意图 | 采纳率 | 主要原因 |" not in improvement_section
