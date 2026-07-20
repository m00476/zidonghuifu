# Agent 审核下拉与意图统计 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 为人工结果提供 Excel 下拉选择，并在 Markdown 报告中按 Agent 意图展示审核结果与采纳率。

**Architecture:** 日志模块继续是工作簿结构的唯一入口，在表头迁移后为 `人工结果` 列添加 openpyxl 数据验证。报告模块复用既有的 Agent 行过滤规则，先汇总总体结果，再按意图聚合后输出固定列的 Markdown 表格。

**Tech Stack:** Python 3, openpyxl, pytest, Markdown。

---

### Task 1: 人工结果下拉选择

**Files:**
- Modify: `core/logger.py:1-44`
- Test: `tests/test_logger.py:1-116`

- [ ] **Step 1: 写入失败测试，验证迁移后的人工结果列有精确下拉选项**

```python
def test_log_record_adds_review_result_dropdown(tmp_path):
    xlsx = tmp_path / "logs.xlsx"
    log_record(xlsx, {"time": "t", "shop": "s"})
    ws = load_workbook(xlsx).active
    review_column = [cell.value for cell in ws[1]].index("人工结果") + 1
    validation = list(ws.data_validations.dataValidation)[0]
    assert validation.formula1 == '"采用,修改后采用,未采用"'
    assert f"{get_column_letter(review_column)}2:{get_column_letter(review_column)}1048576" in str(validation.sqref)
```

- [ ] **Step 2: 运行测试确认失败**

Run: `D:\zidonghuifu\.venv\Scripts\python.exe -m pytest tests\test_logger.py::test_log_record_adds_review_result_dropdown -q`

Expected: FAIL，因为当前工作簿没有数据验证规则。

- [ ] **Step 3: 在日志模块添加唯一的下拉规则辅助函数，并从表头迁移调用它**

```python
_AGENT_REVIEW_OPTIONS = '"采用,修改后采用,未采用"'

def _ensure_review_result_validation(ws) -> None:
    review_column = [cell.value for cell in ws[1]].index("人工结果") + 1
    target = f"{get_column_letter(review_column)}2:{get_column_letter(review_column)}1048576"
    for validation in ws.data_validations.dataValidation:
        if validation.type == "list" and validation.formula1 == _AGENT_REVIEW_OPTIONS:
            validation.add(target)
            return
    validation = DataValidation(type="list", formula1=_AGENT_REVIEW_OPTIONS, allow_blank=True)
    ws.add_data_validation(validation)
    validation.add(target)
```

在 `_migrate_header(ws)` 的末尾调用 `_ensure_review_result_validation(ws)`；该函数只添加规则，不写入或覆盖任何单元格值。

- [ ] **Step 4: 运行专项测试确认通过**

Run: `D:\zidonghuifu\.venv\Scripts\python.exe -m pytest tests\test_logger.py -q`

Expected: PASS。

- [ ] **Step 5: 提交日志下拉选择功能**

```powershell
git add core/logger.py tests/test_logger.py
git commit -m "feat: add agent review result dropdown"
```

### Task 2: 报告按 Agent 意图统计

**Files:**
- Modify: `core/report.py:22-152`
- Modify: `tests/test_report.py:150-183`
- Modify: `README.md:80-92`
- Modify: `docs/使用手册.md:89-117`

- [ ] **Step 1: 写入失败测试，验证意图统计和采纳率**

```python
def test_generate_report_groups_review_outcomes_by_agent_intent(tmp_path):
    logs = tmp_path / "logs.xlsx"
    report = tmp_path / "report.md"
    for intent, result in [("查询物流", "采用"), ("查询物流", "修改后采用"), ("查询物流", "未采用"), ("取消订单", "")]:
        log_record(logs, {"time": "time", "shop": "shop", "conversation_id": f"{intent}-{result}", "customer_msg": "customer", "order_id": "order", "status": "sent", "ai_reply": "reply", "sent": True, "agent_intent": intent, "agent_review_result": result})
    generate_report(log_xlsx=logs, out_md=report, do_translate=False)
    content = report.read_text(encoding="utf-8")
    assert "## Agent 意图审核统计" in content
    assert "| 查询物流 | 3 | 1 | 1 | 1 | 66.7% |" in content
    assert "| 取消订单 | 1 | 0 | 0 | 0 | - |" in content
```

- [ ] **Step 2: 运行测试确认失败**

Run: `D:\zidonghuifu\.venv\Scripts\python.exe -m pytest tests\test_report.py::test_generate_report_groups_review_outcomes_by_agent_intent -q`

Expected: FAIL，因为报告尚未输出 `Agent 意图审核统计` 表格。

- [ ] **Step 3: 在报告模块聚合并渲染意图表格**

```python
def _agent_intent_review_summary(rows, review_column, intent_column):
    summaries = {}
    for row in rows:
        intent = row[intent_column - 1]
        if intent in (None, ""):
            continue
        summary = summaries.setdefault(str(intent), {"assisted": 0, **{outcome: 0 for outcome in _AGENT_REVIEW_OUTCOMES}})
        summary["assisted"] += 1
        if row[review_column - 1] in _AGENT_REVIEW_OUTCOMES:
            summary[row[review_column - 1]] += 1
    return summaries
```

在总体统计后添加 `## Agent 意图审核统计` 表格，按意图名称排序。采纳率分母是三种有效人工结果的合计，分子是“采用 + 修改后采用”；分母为零时显示 `-`，否则显示一位小数百分比。

- [ ] **Step 4: 运行报告测试确认通过**

Run: `D:\zidonghuifu\.venv\Scripts\python.exe -m pytest tests\test_report.py -q`

Expected: PASS。

- [ ] **Step 5: 更新使用说明并提交**

在 README 与使用手册说明下拉选择和意图表的采纳率口径，然后运行：

```powershell
git add core/report.py tests/test_report.py README.md docs/使用手册.md
git commit -m "feat: group agent review outcomes by intent"
```

### Task 3: 全量验证与主目录合并

**Files:**
- Verify only: `config.yaml`, `main.py`, `core/`, `scripts/`, `tests/`

- [ ] **Step 1: 运行完整测试与语法编译**

```powershell
$env:TMP=(Join-Path (Get-Location) '.tmp'); $env:TEMP=$env:TMP
D:\zidonghuifu\.venv\Scripts\python.exe -m pytest -q
D:\zidonghuifu\.venv\Scripts\python.exe -m compileall -q main.py core scripts
```

Expected: 所有测试通过，编译无输出。

- [ ] **Step 2: 检查安全配置并合并**

```powershell
D:\zidonghuifu\.venv\Scripts\python.exe -c "from core.config_loader import load_config; from main import select_run_mode; cfg=load_config('config.yaml'); print(cfg['agent']['enabled'], cfg['agent']['mode'], cfg['send']['auto_send'], select_run_mode([], cfg))"
git -C D:\zidonghuifu merge --no-ff codex/agent-review-metrics -m "merge: add agent review metrics"
```

Expected: 合并前安全输出为 `True shadow False browser`，主目录合并后重新运行完整测试通过。
