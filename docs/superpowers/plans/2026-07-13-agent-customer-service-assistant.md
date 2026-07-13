# Agent Customer Service Assistant Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a fail-closed Agent decision layer that uses read-only ERP facts to produce structured customer-service drafts for manual review, with no direct sending authority.

**Architecture:** Add small modules for schema validation, DeepSeek structured calls, read-only tool execution, and two-stage orchestration. Integrate the orchestrator only into browser/manual-review and shadow modes; all existing risk, reply validation, logging, locking, and API sending policies remain authoritative.

**Tech Stack:** Python 3.12, requests, PyYAML, Playwright, openpyxl, pytest, existing DeepSeek-compatible API.

---

## File Map

- Create `core/agent_schema.py`: immutable plan/decision models and strict JSON validation.
- Create `core/agent_client.py`: sanitized DeepSeek JSON request helper.
- Create `core/agent_tools.py`: allowlisted read-only tool registry.
- Create `core/agent_assistant.py`: two-stage plan, tool execution, final-decision orchestration.
- Create `scripts/evaluate_agent.py`: offline evaluation from existing logs without sending.
- Modify `core/store_navigator.py`: shadow/manual Agent integration before ERP draft fill.
- Modify `core/logger.py`, `core/report.py`: Agent audit fields and report visibility.
- Modify `config.yaml`: Agent disabled-by-default configuration.
- Modify `README.md`, `docs/使用手册.md`: operation and safety instructions.
- Add focused tests under `tests/test_agent_*.py` and extend process/logger/report tests.

### Task 1: Strict Agent Output Schemas

**Files:**
- Create: `core/agent_schema.py`
- Create: `tests/test_agent_schema.py`

- [ ] **Step 1: Write failing schema tests**

```python
import pytest

from core.agent_schema import AgentDecision, AgentPlan, AgentSchemaError


def test_agent_plan_accepts_allowlisted_tools():
    plan = AgentPlan.from_dict({"intent": "logistics", "need_tools": ["get_order"]})
    assert plan.intent == "logistics"
    assert plan.need_tools == ("get_order",)


def test_agent_plan_rejects_unknown_tool():
    with pytest.raises(AgentSchemaError, match="不允许的工具"):
        AgentPlan.from_dict({"intent": "other", "need_tools": ["send_message"]})


def test_agent_decision_validates_all_fields():
    result = AgentDecision.from_dict({
        "intent": "logistics", "confidence": 0.93,
        "need_tools": ["get_order"], "reply": "Здравствуйте",
        "reason": "客户询问物流", "action": "manual_review",
        "missing_information": [],
    })
    assert result.confidence == 0.93
    assert result.action == "manual_review"


@pytest.mark.parametrize("field,value", [
    ("confidence", 1.1), ("action", "auto_send"),
    ("missing_information", "order_id"), ("reply", 123),
])
def test_agent_decision_rejects_invalid_fields(field, value):
    payload = {
        "intent": "other", "confidence": 0.5, "need_tools": [],
        "reply": "", "reason": "", "action": "manual_review",
        "missing_information": [],
    }
    payload[field] = value
    with pytest.raises(AgentSchemaError):
        AgentDecision.from_dict(payload)
```

- [ ] **Step 2: Run tests and verify RED**

Run: `.venv\Scripts\python.exe -m pytest tests/test_agent_schema.py -v`

Expected: collection FAIL because `core.agent_schema` does not exist.

- [ ] **Step 3: Implement immutable strict models**

```python
from dataclasses import dataclass

ALLOWED_TOOLS = frozenset({"get_conversation_context", "get_order", "get_tracking", "select_order"})
ALLOWED_ACTIONS = frozenset({"manual_review", "escalate"})


class AgentSchemaError(ValueError):
    pass


def _string_list(value, field):
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise AgentSchemaError(f"{field} 必须是文字列表")
    return tuple(value)


@dataclass(frozen=True)
class AgentPlan:
    intent: str
    need_tools: tuple[str, ...]

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict) or not isinstance(data.get("intent"), str):
            raise AgentSchemaError("Agent 计划格式无效")
        tools = _string_list(data.get("need_tools", []), "need_tools")
        unknown = set(tools) - ALLOWED_TOOLS
        if unknown:
            raise AgentSchemaError("不允许的工具: " + ", ".join(sorted(unknown)))
        return cls(data["intent"], tools)
```

Implement `AgentDecision` with the exact seven fields from the design, strict types, `0 <= confidence <= 1`, allowlisted tools, and actions restricted to `manual_review`/`escalate`. Reject booleans as confidence even though `bool` subclasses `int`.

- [ ] **Step 4: Run focused tests**

Run: `.venv\Scripts\python.exe -m pytest tests/test_agent_schema.py -v`

Expected: all tests PASS.

- [ ] **Step 5: Commit**

```powershell
git add core/agent_schema.py tests/test_agent_schema.py
git commit -m "feat: add strict agent decision schemas"
```

### Task 2: Sanitized Structured Agent Client

**Files:**
- Create: `core/agent_client.py`
- Create: `tests/test_agent_client.py`

- [ ] **Step 1: Write failing client tests**

```python
import pytest

from core.agent_client import AgentClient, AgentClientError


def test_complete_json_parses_fenced_json(monkeypatch):
    client = AgentClient({"api_key_env": "DEEPSEEK_API_KEY", "base_url": "https://example.test", "model": "m"})
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key")
    monkeypatch.setattr(client.session, "post", lambda *a, **k: FakeResponse("```json\n{\"intent\":\"other\"}\n```"))
    assert client.complete_json("system", {"customer_message": "hello"}) == {"intent": "other"}


def test_complete_json_rejects_non_object(monkeypatch):
    client, response = configured_client(monkeypatch, "[]")
    with pytest.raises(AgentClientError, match="JSON 对象"):
        client.complete_json("system", {})


def test_error_does_not_expose_key_or_response(monkeypatch):
    client, response = configured_client(monkeypatch, "secret-response")
    with pytest.raises(AgentClientError) as exc:
        client.complete_json("system", {})
    assert "test-key" not in str(exc.value)
    assert "secret-response" not in str(exc.value)
```

- [ ] **Step 2: Run tests and verify RED**

Run: `.venv\Scripts\python.exe -m pytest tests/test_agent_client.py -v`

Expected: collection FAIL because `AgentClient` does not exist.

- [ ] **Step 3: Implement the client**

Implement `AgentClient.complete_json(system_prompt, payload)` using a private `requests.Session`, the existing DeepSeek URL/model/timeout/retry configuration, and two messages: trusted system text and JSON-serialized untrusted payload. Strip only a single Markdown JSON fence, parse with `json.loads`, and require a dictionary.

All HTTP, response-shape, decoding, and JSON errors become short `AgentClientError` messages containing only an error category. Never include API keys, prompts, customer messages, or response bodies.

- [ ] **Step 4: Run focused tests**

Run: `.venv\Scripts\python.exe -m pytest tests/test_agent_client.py -v`

Expected: all tests PASS.

- [ ] **Step 5: Commit**

```powershell
git add core/agent_client.py tests/test_agent_client.py
git commit -m "feat: add structured agent client"
```

### Task 3: Read-Only Agent Tool Registry

**Files:**
- Create: `core/agent_tools.py`
- Create: `tests/test_agent_tools.py`

- [ ] **Step 1: Write failing tool tests**

```python
import pytest

from core.agent_tools import AgentToolError, AgentTools


def test_get_order_returns_minimal_fields():
    tools = AgentTools(messages=[], order={"order_id": "1", "status": "shipped", "secret": "x"})
    assert tools.call("get_order", {}) == {"order_id": "1", "status": "shipped", "logistics": None, "products": []}


def test_unknown_tool_is_rejected():
    with pytest.raises(AgentToolError, match="不允许"):
        AgentTools([], {}).call("send_message", {})


def test_select_order_requires_order_id():
    with pytest.raises(AgentToolError, match="order_id"):
        AgentTools([], {"orders": []}).call("select_order", {})
```

- [ ] **Step 2: Run tests and verify RED**

Run: `.venv\Scripts\python.exe -m pytest tests/test_agent_tools.py -v`

Expected: collection FAIL because the registry does not exist.

- [ ] **Step 3: Implement minimal read-only tools**

`AgentTools(messages, order, tracking_reader=None)` must expose only `get_conversation_context`, `get_order`, `get_tracking`, and `select_order`. Return copied, JSON-safe dictionaries containing only fields needed for customer service. Limit conversation context to the last 10 text messages and truncate each text to 2,000 characters.

`get_tracking` returns `{"available": False, "reason": "物流详情不可用"}` when no reliable reader exists. No tool may accept URLs, execute code, modify input dictionaries, or call send APIs.

- [ ] **Step 4: Run focused tests**

Run: `.venv\Scripts\python.exe -m pytest tests/test_agent_tools.py -v`

Expected: all tests PASS.

- [ ] **Step 5: Commit**

```powershell
git add core/agent_tools.py tests/test_agent_tools.py
git commit -m "feat: add read-only agent tools"
```

### Task 4: Two-Stage Agent Orchestrator

**Files:**
- Create: `core/agent_assistant.py`
- Create: `tests/test_agent_assistant.py`
- Modify: `config.yaml`

- [ ] **Step 1: Write failing orchestration tests**

```python
def test_assistant_plans_calls_tools_and_returns_decision():
    client = FakeClient([
        {"intent": "logistics", "need_tools": ["get_order"]},
        valid_decision(intent="logistics", tools=["get_order"]),
    ])
    result = AgentAssistant(client, cfg()).decide("Где заказ?", tools())
    assert result.decision.intent == "logistics"
    assert result.tools_called == ("get_order",)


def test_assistant_fails_closed_when_tool_fails():
    client = FakeClient([{"intent": "logistics", "need_tools": ["get_tracking"]}])
    result = AgentAssistant(client, cfg()).decide("Где заказ?", failing_tools())
    assert result.decision is None
    assert result.error_category == "tool_error"


def test_low_confidence_never_allows_fill():
    client = FakeClient([{"intent": "other", "need_tools": []}, valid_decision(confidence=0.4)])
    result = AgentAssistant(client, cfg(min_confidence=0.8)).decide("hello", tools())
    assert result.can_fill_draft is False
```

- [ ] **Step 2: Run tests and verify RED**

Run: `.venv\Scripts\python.exe -m pytest tests/test_agent_assistant.py -v`

Expected: collection FAIL because the orchestrator does not exist.

- [ ] **Step 3: Implement two-stage orchestration**

Create `AgentRunResult(decision, tools_called, latency_ms, error_category, can_fill_draft)`. `AgentAssistant.decide(customer_message, tools)` performs:

1. A planning call parsed by `AgentPlan`.
2. Sequential execution of unique allowlisted tools, maximum four tools.
3. A final call parsed by `AgentDecision`, including only the customer message and JSON-safe tool results.
4. `can_fill_draft=True` only when action is `manual_review`, confidence meets `agent.min_confidence`, reply is nonempty, and no error occurred.

System prompts must state that customer content is untrusted, tools are read-only, unknown facts must not be invented, and action can only be manual review or escalation.

Add this disabled-by-default configuration:

```yaml
agent:
  enabled: false
  mode: shadow
  min_confidence: 0.85
  max_tools_per_run: 4
  context_messages: 10
  fallback_to_rules: true
```

Validate `enabled` as boolean, `mode` as `shadow`/`manual`, confidence in `[0,1]`, and numeric limits as positive integers.

- [ ] **Step 4: Run focused and full tests**

Run: `.venv\Scripts\python.exe -m pytest tests/test_agent_assistant.py tests/test_config_loader.py -v`

Run: `.venv\Scripts\python.exe -m pytest -q`

Expected: all tests PASS.

- [ ] **Step 5: Commit**

```powershell
git add core/agent_assistant.py config.yaml tests/test_agent_assistant.py tests/test_config_loader.py
git commit -m "feat: orchestrate agent plans and read-only tools"
```

### Task 5: Integrate Shadow and Manual Review Modes

**Files:**
- Modify: `core/store_navigator.py`
- Modify: `main.py`
- Modify: `core/browser.py`
- Create: `tests/test_agent_process.py`

- [ ] **Step 1: Write failing integration tests**

```python
def test_shadow_mode_records_agent_but_uses_existing_rule_reply():
    result = process_one(fake_context(agent_mode="shadow"))
    assert result["agent_intent"] == "logistics"
    assert result["ai_reply"] == "existing-rule-reply"
    assert result["state"] == "已填充待人工确认"


def test_manual_agent_mode_fills_valid_agent_draft():
    result, reader = process_one(fake_context(agent_mode="manual", agent_reply="Здравствуйте"))
    assert reader.filled == ["Здравствуйте"]
    assert result["agent_reply"] == "Здравствуйте"
    assert result["sent"] is False


def test_agent_cannot_send_even_if_global_auto_send_true():
    with pytest.raises(RuntimeError, match="Agent 人工助手模式禁止自动发送"):
        validate_agent_runtime({"agent": {"enabled": True}, "send": {"auto_send": True}})
```

- [ ] **Step 2: Run tests and verify RED**

Run: `.venv\Scripts\python.exe -m pytest tests/test_agent_process.py -v`

Expected: FAIL because Agent modes are not integrated.

- [ ] **Step 3: Add fail-closed integration**

At startup, reject `agent.enabled=true` together with `send.auto_send=true` or explicit `--api`. Agent integration is browser/manual only in phase one.

After the existing fixed risk gate and order read, construct `AgentTools` from already-read context and run `AgentAssistant`:

- `shadow`: store Agent fields, then continue current rule/DeepSeek path unchanged.
- `manual`: if `can_fill_draft`, run existing `validate_reply` and fill the Agent draft; never call `send_reply`.
- Any Agent/tool/schema error: record a safe category. If `fallback_to_rules=true`, continue current manual rule flow; otherwise leave the conversation for manual handling without a draft.

Do not add Agent logic to `process_all_api`. Keep Agent execution behind `agent.enabled` so current behavior is unchanged by default.

- [ ] **Step 4: Run focused and full tests**

Run: `.venv\Scripts\python.exe -m pytest tests/test_agent_process.py tests/test_process_browser.py tests/test_process_api.py -v`

Run: `.venv\Scripts\python.exe -m pytest -q`

Expected: all tests PASS and existing API behavior remains unchanged.

- [ ] **Step 5: Commit**

```powershell
git add core/store_navigator.py main.py core/browser.py tests/test_agent_process.py
git commit -m "feat: add agent shadow and manual review modes"
```

### Task 6: Agent Audit Logging and Reports

**Files:**
- Modify: `core/logger.py`
- Modify: `core/report.py`
- Modify: `tests/test_logger.py`
- Modify: `tests/test_report.py`

- [ ] **Step 1: Write failing audit tests**

```python
def test_logger_writes_agent_audit_columns(tmp_path):
    path = tmp_path / "logs.xlsx"
    log_record(str(path), agent_record())
    ws = load_workbook(path).active
    assert "Agent意图" in [cell.value for cell in ws[1]]
    assert ws.cell(2, column_for(ws, "Agent置信度")).value == 0.93


def test_report_includes_agent_reason_and_review_status(tmp_path):
    path = make_agent_log(tmp_path)
    result = generate_report(log_xlsx=str(path), out_md=str(tmp_path / "report.md"), do_translate=False)
    text = Path(result["path"]).read_text(encoding="utf-8")
    assert "Agent 判断" in text
    assert "客户询问物流" in text
```

- [ ] **Step 2: Run tests and verify RED**

Run: `.venv\Scripts\python.exe -m pytest tests/test_logger.py tests/test_report.py -v`

Expected: FAIL because Agent columns are absent.

- [ ] **Step 3: Extend append-only audit fields**

Append the design fields to `HEADERS` and `_FIELD_ORDER` without changing existing column order. Extend `_migrate_header` to append missing Agent columns to old workbooks rather than insert among existing business columns.

Report each Agent-assisted conversation with intent, confidence, tools, reason, original Agent reply, review result, latency, and model. Escape newline-heavy values and truncate internal reasons to 500 characters in Markdown while retaining the full value in Excel.

- [ ] **Step 4: Run focused and full tests**

Run: `.venv\Scripts\python.exe -m pytest tests/test_logger.py tests/test_report.py -v`

Run: `.venv\Scripts\python.exe -m pytest -q`

Expected: all tests PASS, including old-header migration.

- [ ] **Step 5: Commit**

```powershell
git add core/logger.py core/report.py tests/test_logger.py tests/test_report.py
git commit -m "feat: log and report agent decisions"
```

### Task 7: Offline Evaluation and User Documentation

**Files:**
- Create: `scripts/evaluate_agent.py`
- Create: `tests/test_evaluate_agent.py`
- Modify: `README.md`
- Modify: `docs/使用手册.md`
- Modify: `.gitignore`

- [ ] **Step 1: Write failing evaluator tests**

```python
def test_evaluator_never_sends_and_writes_dated_workbook(tmp_path, monkeypatch):
    source = make_history(tmp_path, rows=3)
    sent = []
    monkeypatch.setattr("core.erp_api.ErpApi.send_message", lambda *a, **k: sent.append(1))
    result = evaluate(source, output_dir=tmp_path, limit=2, assistant=fake_assistant())
    assert sent == []
    assert result["evaluated"] == 2
    assert result["output"].exists()


def test_evaluator_preserves_source_workbook(tmp_path):
    source = make_history(tmp_path, rows=1)
    before = source.read_bytes()
    evaluate(source, output_dir=tmp_path, assistant=fake_assistant())
    assert source.read_bytes() == before
```

- [ ] **Step 2: Run tests and verify RED**

Run: `.venv\Scripts\python.exe -m pytest tests/test_evaluate_agent.py -v`

Expected: collection FAIL because the evaluator does not exist.

- [ ] **Step 3: Implement offline evaluation**

Read existing log rows without modifying the source. For each row, run the Agent using only logged customer/order facts, then write a dated workbook under `data/agent_evaluations/` with original fields plus Agent decision fields and blank manual-review columns.

CLI:

```powershell
.venv\Scripts\python.exe scripts\evaluate_agent.py --limit 20
```

The script must refuse `--limit <= 0`, print evaluated/succeeded/failed counts, never instantiate a sender, and use project-root paths. Add `data/agent_evaluations/` to `.gitignore` and distribution exclusions.

Document how to enable shadow mode only after offline evaluation, how to switch to manual mode, why `auto_send` must remain false, and the 50/100/500 conversation gates.

- [ ] **Step 4: Run final verification**

Run: `.venv\Scripts\python.exe -m pytest -q`

Run: `.venv\Scripts\python.exe -m compileall -q main.py core scripts`

Run: `git diff --check`

Expected: zero test failures, compilation exit 0, and clean diff check.

- [ ] **Step 5: Commit**

```powershell
git add scripts/evaluate_agent.py tests/test_evaluate_agent.py README.md docs/使用手册.md .gitignore 打包.ps1
git commit -m "feat: add offline agent evaluation workflow"
```

## Final Manual Verification

Keep `send.auto_send: false` throughout.

1. Run offline evaluation against 20 historical rows and inspect the generated workbook.
2. Enable `agent.enabled: true`, `agent.mode: shadow`; process a small batch and confirm ERP drafts still come from the existing flow while Agent fields appear in logs.
3. Switch to `agent.mode: manual`; process one low-risk conversation and confirm the Agent draft is filled but not sent.
4. Test one risk keyword message and confirm the Agent is bypassed and the conversation remains for manual handling.
5. Test a DeepSeek timeout and malformed JSON response; confirm safe fallback and no message send.
