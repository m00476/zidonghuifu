# Agent 审核反馈与改进建议 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在日志中记录人工未采用原因和备注，并在报告中显示原因分布与低采纳意图的改进建议。

**Architecture:** `core.logger` 继续管理表头迁移和 Excel 下拉；`core.report` 基于已有审核结果做本地原因聚合并输出 Markdown 建议区块。不调用外部模型。

**Tech Stack:** Python 3, openpyxl, pytest, Markdown。

---

### Task 1: 追加人工反馈列

**Files:**
- Modify: `core/logger.py`
- Test: `tests/test_logger.py`

- [ ] **Step 1: 写失败测试**

```python
def test_log_record_adds_feedback_columns_and_reason_dropdown(tmp_path):
    xlsx = tmp_path / "logs.xlsx"
    log_record(xlsx, {"time": "t"})
    ws = load_workbook(xlsx).active
    headers = [cell.value for cell in ws[1]]
    assert headers[-2:] == ["未采用原因", "人工备注"]
    assert any(v.formula1 == '"信息不准确,语气不合适,承诺不合规,理解错误,内容不完整,其他"' for v in ws.data_validations.dataValidation)
```

- [ ] **Step 2: 运行失败测试**

Run: `D:\zidonghuifu\.venv\Scripts\python.exe -m pytest tests\test_logger.py::test_log_record_adds_feedback_columns_and_reason_dropdown -q`

Expected: FAIL，因为新列与原因下拉尚未存在。

- [ ] **Step 3: 最小实现**

在 `HEADERS` 末尾追加 `未采用原因`、`人工备注`，在 `_FIELD_ORDER` 追加 `agent_review_reason`、`agent_review_note`。为原因列添加唯一 list 数据验证，范围为第 2 至 1048576 行；迁移只能追加表头和规则，不得覆盖值。

- [ ] **Step 4: 通过测试并提交**

Run: `D:\zidonghuifu\.venv\Scripts\python.exe -m pytest tests\test_logger.py -q`

Expected: PASS。

Commit: `git add core/logger.py tests/test_logger.py && git commit -m "feat: record agent review feedback"`

### Task 2: 生成 Agent 改进建议

**Files:**
- Modify: `core/report.py`
- Modify: `tests/test_report.py`
- Modify: `README.md`
- Modify: `docs/使用手册.md`

- [ ] **Step 1: 写失败测试**

```python
def test_generate_report_lists_feedback_and_low_adoption_intents(tmp_path):
    # 退款咨询有 3 条有效审核：采用 1，未采用 2；两条原因均为承诺不合规。
    generate_report(log_xlsx=logs, out_md=report, do_translate=False)
    content = report.read_text(encoding="utf-8")
    assert "## Agent 改进建议" in content
    assert "- 承诺不合规: 2 次 (100.0%)" in content
    assert "| 退款咨询 | 33.3% | 承诺不合规 |" in content
```

- [ ] **Step 2: 运行失败测试**

Run: `D:\zidonghuifu\.venv\Scripts\python.exe -m pytest tests\test_report.py::test_generate_report_lists_feedback_and_low_adoption_intents -q`

Expected: FAIL，因为改进建议尚未生成。

- [ ] **Step 3: 最小实现**

只统计 `Agent意图` 非空、人工结果为 `未采用` 或 `修改后采用` 且原因完全匹配下拉值的行。原因按次数降序、名称升序显示次数和占比。有效人工结果至少 3 条且采纳率低于 70% 的意图进入表格；主要原因取该意图原因次数最多、名称最小者。没有合格意图时显示 `当前没有需要优先改进的意图`。

- [ ] **Step 4: 测试、文档与提交**

Run: `D:\zidonghuifu\.venv\Scripts\python.exe -m pytest tests\test_report.py -q`

Expected: PASS。

文档说明原因下拉、备注可选、改进建议口径。Commit: `git add core/report.py tests/test_report.py README.md docs/使用手册.md && git commit -m "feat: add agent improvement suggestions"`

### Task 3: 完整验证与合并

**Files:**
- Verify only: `config.yaml`, `main.py`, `core/`, `scripts/`, `tests/`

- [ ] **Step 1: 完整验证**

Run: `D:\zidonghuifu\.venv\Scripts\python.exe -m pytest -q` and `D:\zidonghuifu\.venv\Scripts\python.exe -m compileall -q main.py core scripts`.

Expected: 所有测试通过，编译无输出；配置检查输出 `True shadow False browser`。

- [ ] **Step 2: 合并与主目录复验**

Run: `git -C D:\zidonghuifu merge --no-ff codex/agent-review-feedback -m "merge: add agent review feedback"`.

Expected: 主目录保留影子模式与不自动发送，并包含原因下拉和改进建议。
