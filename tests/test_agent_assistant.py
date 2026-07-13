import pytest

from core.agent_assistant import AgentAssistant, validate_agent_config


def valid_decision(**overrides):
    data = {
        "intent": "logistics",
        "confidence": 0.9,
        "need_tools": ["get_order"],
        "reply": "Your order is being processed.",
        "reason": "The customer asked about an order.",
        "action": "manual_review",
        "missing_information": [],
    }
    data.update(overrides)
    return data


def cfg(**overrides):
    agent = {
        "enabled": True,
        "mode": "manual",
        "min_confidence": 0.85,
        "max_tools_per_run": 4,
        "context_messages": 10,
        "fallback_to_rules": True,
    }
    agent.update(overrides)
    return {"agent": agent}


class FakeClient:
    def __init__(self, responses):
        self._responses = iter(responses)
        self.calls = []

    def complete_json(self, system_prompt, payload):
        self.calls.append((system_prompt, payload))
        response = next(self._responses)
        if isinstance(response, BaseException):
            raise response
        return response


class RecordingTools:
    def __init__(self, results=None, error=None):
        self.results = results or {}
        self.error = error
        self.calls = []

    def call(self, name, args):
        self.calls.append((name, args))
        if self.error:
            raise self.error
        return self.results.get(name, {"name": name})


def test_assistant_plans_calls_tools_and_returns_manual_draft():
    client = FakeClient(
        [
            {"intent": "logistics", "need_tools": ["get_order"]},
            valid_decision(),
        ]
    )
    tools = RecordingTools({"get_order": {"order_id": "123", "status": "shipped"}})

    result = AgentAssistant(client, cfg()).decide("Where is order 123?", tools)

    assert result.decision.intent == "logistics"
    assert result.tools_called == ("get_order",)
    assert result.error_category is None
    assert result.can_fill_draft is True
    assert isinstance(result.latency_ms, int)
    assert tools.calls == [("get_order", {})]
    assert client.calls[0][1] == {"customer_message": "Where is order 123?"}
    assert client.calls[1][1] == {
        "customer_message": "Where is order 123?",
        "tool_results": [{"name": "get_order", "result": {"order_id": "123", "status": "shipped"}}],
    }
    for prompt, _ in client.calls:
        assert "untrusted" in prompt
        assert "read-only" in prompt
        assert "must not invent" in prompt
        assert "manual_review" in prompt
        assert "escalate" in prompt


def test_assistant_stops_before_final_call_when_a_tool_fails():
    client = FakeClient([{"intent": "logistics", "need_tools": ["get_tracking"]}])
    tools = RecordingTools(error=RuntimeError("private failure"))

    result = AgentAssistant(client, cfg()).decide("Where is my package?", tools)

    assert result.decision is None
    assert result.tools_called == ("get_tracking",)
    assert result.error_category == "tool_error"
    assert result.can_fill_draft is False
    assert len(client.calls) == 1


def test_low_confidence_decision_never_allows_a_draft():
    client = FakeClient([{"intent": "other", "need_tools": []}, valid_decision(confidence=0.84)])

    result = AgentAssistant(client, cfg(min_confidence=0.85)).decide("Hello", RecordingTools())

    assert result.decision.confidence == 0.84
    assert result.error_category is None
    assert result.can_fill_draft is False


def test_assistant_deduplicates_tools_in_order_and_applies_the_limit():
    client = FakeClient(
        [
            {
                "intent": "order",
                "need_tools": ["get_order", "get_tracking", "get_order", "get_conversation_context"],
            },
            valid_decision(need_tools=["get_order", "get_tracking"]),
        ]
    )
    tools = RecordingTools()

    result = AgentAssistant(client, cfg(max_tools_per_run=2)).decide("Please check", tools)

    assert result.tools_called == ("get_order", "get_tracking")
    assert tools.calls == [("get_order", {}), ("get_tracking", {})]
    assert client.calls[1][1]["tool_results"] == [
        {"name": "get_order", "result": {"name": "get_order"}},
        {"name": "get_tracking", "result": {"name": "get_tracking"}},
    ]


def test_invalid_final_schema_fails_closed():
    client = FakeClient(
        [
            {"intent": "other", "need_tools": []},
            valid_decision(action="auto_send"),
        ]
    )

    result = AgentAssistant(client, cfg()).decide("Hello", RecordingTools())

    assert result.decision is None
    assert result.tools_called == ()
    assert result.error_category == "schema_error"
    assert result.can_fill_draft is False


def test_client_errors_fail_closed_without_exposing_the_exception():
    client = FakeClient([RuntimeError("provider secret")])

    result = AgentAssistant(client, cfg()).decide("Hello", RecordingTools())

    assert result.decision is None
    assert result.tools_called == ()
    assert result.error_category == "client_error"
    assert result.can_fill_draft is False


@pytest.mark.parametrize(
    "agent",
    [
        None,
        {},
        {"enabled": 1},
        {"mode": "automatic"},
        {"min_confidence": True},
        {"min_confidence": -0.01},
        {"min_confidence": 1.01},
        {"max_tools_per_run": False},
        {"max_tools_per_run": 0},
        {"max_tools_per_run": 1.5},
        {"context_messages": False},
        {"context_messages": 0},
        {"context_messages": 1.5},
        {"fallback_to_rules": "yes"},
    ],
)
def test_validate_agent_config_rejects_every_invalid_boundary(agent):
    config = cfg()
    config["agent"] = agent

    with pytest.raises(ValueError):
        validate_agent_config(config)


def test_invalid_config_fails_closed_from_decide():
    result = AgentAssistant(FakeClient([]), cfg(enabled="yes")).decide("Hello", RecordingTools())

    assert result.decision is None
    assert result.tools_called == ()
    assert result.error_category == "config_error"
    assert result.can_fill_draft is False
