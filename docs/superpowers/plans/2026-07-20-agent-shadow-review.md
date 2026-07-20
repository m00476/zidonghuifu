# Agent Shadow Review Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn on the read-only Agent shadow mode and summarize the operator-entered review outcomes in the existing report.

**Architecture:** Keep the existing browser/manual flow unchanged: the Agent runs only to produce audit data while the rule-based draft remains in use. Operators enter `采用`, `修改后采用`, or `未采用` in the final `人工结果` Excel column; `core.report` counts only those exact values and displays the counts without modifying workbook data.

**Tech Stack:** Python 3.12, PyYAML, openpyxl, pytest.

---

## File Map

- Modify `config.yaml`: enable the Agent in `shadow` mode and retain manual-only sending.
- Modify `core/report.py`: calculate and render review outcome counts for Agent-assisted rows.
- Modify `tests/test_config_loader.py`: lock the safe shadow configuration.
- Modify `tests/test_report.py`: cover exact review outcome counting and ignored invalid values.
- Modify `README.md`, `docs/使用手册.md`: tell operators where and how to record outcomes.

### Task 1: Enable Safe Shadow Mode

**Files:**
- Modify: `config.yaml`
- Modify: `tests/test_config_loader.py`

- [ ] **Step 1: Write the failing configuration test**

```python
def test_config_enables_agent_shadow_mode_with_manual_send_only():
    cfg = load_config("config.yaml")

    assert cfg["agent"]["enabled"] is True
    assert cfg["agent"]["mode"] == "shadow"
    assert cfg["send"]["auto_send"] is False
```

- [ ] **Step 2: Run the focused test and verify RED**

Run: `.venv\Scripts\python.exe -m pytest tests/test_config_loader.py::test_config_enables_agent_shadow_mode_with_manual_send_only -v`

Expected: FAIL because `agent.enabled` is currently `false`.

- [ ] **Step 3: Enable only shadow mode in configuration**

Change the existing configuration block to:

```yaml
agent:
  enabled: true
  mode: "shadow"
  min_confidence: 0.85
  max_tools_per_run: 4
  context_messages: 10
  fallback_to_rules: true
```

Keep the existing send block value exactly as:

```yaml
send:
  auto_send: false
```

- [ ] **Step 4: Run focused configuration tests**

Run: `.venv\Scripts\python.exe -m pytest tests/test_config_loader.py tests/test_run_mode.py -q`

Expected: PASS. The runtime guard continues to reject Agent plus API mode or automatic send.

- [ ] **Step 5: Commit the safe configuration**

```powershell
git add config.yaml tests/test_config_loader.py
git commit -m "config: enable agent shadow mode"
```

### Task 2: Count Operator Review Outcomes in Reports

**Files:**
- Modify: `core/report.py`
- Modify: `tests/test_report.py`

- [ ] **Step 1: Write the failing report test**

```python
def test_report_counts_exact_agent_review_outcomes(tmp_path):
    logs = tmp_path / "logs.xlsx"
    report = tmp_path / "report.md"
    log_record(logs, {
        "time": "t1", "shop": "s", "conversation_id": "c1",
        "agent_intent": "logistics", "agent_review_result": "采用",
    })
    log_record(logs, {
        "time": "t2", "shop": "s", "conversation_id": "c2",
        "agent_intent": "logistics", "agent_review_result": "修改后采用",
    })
    log_record(logs, {
        "time": "t3", "shop": "s", "conversation_id": "c3",
        "agent_intent": "logistics", "agent_review_result": "未采用",
    })
    log_record(logs, {
        "time": "t4", "shop": "s", "conversation_id": "c4",
        "agent_intent": "logistics", "agent_review_result": "待检查",
    })

    generate_report(log_xlsx=logs, out_md=report, do_translate=False)

    text = report.read_text(encoding="utf-8")
    assert "采用: 1" in text
    assert "修改后采用: 1" in text
    assert "未采用: 1" in text
    assert "待检查" not in text.split("## Agent 审核统计", 1)[1].split("\n", 5)[0]
```

- [ ] **Step 2: Run the focused test and verify RED**

Run: `.venv\Scripts\python.exe -m pytest tests/test_report.py::test_report_counts_exact_agent_review_outcomes -v`

Expected: FAIL because the report has no `Agent 审核统计` section.

- [ ] **Step 3: Add a pure outcome counter and Markdown section**

Add the following helper near the report constants:

```python
_AGENT_REVIEW_OUTCOMES = ("采用", "修改后采用", "未采用")


def _agent_review_counts(rows, review_index):
    counts = {outcome: 0 for outcome in _AGENT_REVIEW_OUTCOMES}
    for row in rows:
        value = row[review_index]
        if value in counts:
            counts[value] += 1
    return counts
```

After loading report rows, if the worksheet has the `人工结果` column and at least one row has Agent data, append:

```python
L += [
    "", "---", "## Agent 审核统计",
    f"- 采用: {counts['采用']}",
    f"- 修改后采用: {counts['修改后采用']}",
    f"- 未采用: {counts['未采用']}",
]
```

Use the exact existing header name `人工结果`; if a legacy workbook lacks it, do not add the section and do not raise an error.

- [ ] **Step 4: Run focused and regression report tests**

Run: `.venv\Scripts\python.exe -m pytest tests/test_report.py tests/test_logger.py -q`

Expected: PASS. Existing report layout and old workbook migration tests remain green.

- [ ] **Step 5: Commit report statistics**

```powershell
git add core/report.py tests/test_report.py
git commit -m "feat: summarize agent review outcomes"
```

### Task 3: Document the Spreadsheet Review Workflow

**Files:**
- Modify: `README.md`
- Modify: `docs/使用手册.md`

- [ ] **Step 1: Add an operator instruction section**

Add concise text stating:

```markdown
处理后打开 `data/logs.xlsx`，在最后一列“人工结果”填写：
`采用`、`修改后采用` 或 `未采用`。不要改动前面的 Agent 列。
报告会统计这三个结果；空白或其他文字不计入统计。
```

State that shadow mode retains the rule-based ERP draft and never sends automatically.

- [ ] **Step 2: Check documentation references**

Run: `rg -n "shadow|人工结果|自动发送|采用" README.md docs/使用手册.md`

Expected: The documents mention the three exact review values and `auto_send: false`.

- [ ] **Step 3: Commit operator documentation**

```powershell
git add README.md docs/使用手册.md
git commit -m "docs: explain agent shadow review labels"
```

### Task 4: Final Verification

**Files:**
- Verify only.

- [ ] **Step 1: Run the full suite and compilation check**

Run:

```powershell
$env:TMP = (Join-Path (Get-Location) '.tmp')
$env:TEMP = $env:TMP
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m compileall -q main.py core scripts
git diff --check
```

Expected: all tests pass, compilation exits with code 0, and `git diff --check` has no output.

- [ ] **Step 2: Confirm the final safety configuration**

Run:

```powershell
.\.venv\Scripts\python.exe -c "from core.config_loader import load_config; from main import select_run_mode; c=load_config('config.yaml'); print(c['agent']['enabled'], c['agent']['mode'], c['send']['auto_send'], select_run_mode([], c))"
```

Expected output: `True shadow False browser`.
