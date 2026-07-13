from dataclasses import FrozenInstanceError, fields

import pytest

from core.agent_schema import (
    ALLOWED_ACTIONS,
    ALLOWED_TOOLS,
    AgentDecision,
    AgentPlan,
    AgentSchemaError,
)


def valid_decision(**overrides):
    data = {
        "intent": "查询物流",
        "confidence": 0.9,
        "need_tools": ["get_tracking"],
        "reply": "正在为您查询物流信息。",
        "reason": "用户询问包裹进度",
        "action": "manual_review",
        "missing_information": [],
    }
    data.update(overrides)
    return data


def test_allowed_constants_are_immutable_whitelists():
    assert ALLOWED_TOOLS == frozenset(
        {"get_conversation_context", "get_order", "get_tracking", "select_order"}
    )
    assert ALLOWED_ACTIONS == frozenset({"manual_review", "escalate"})


def test_plan_accepts_allowed_tools_and_defaults_to_empty_tuple():
    plan = AgentPlan.from_dict({"intent": "查询物流", "need_tools": ["get_tracking"]})
    default_plan = AgentPlan.from_dict({"intent": "问候"})

    assert plan == AgentPlan(intent="查询物流", need_tools=("get_tracking",))
    assert default_plan.need_tools == ()


def test_plan_rejects_unknown_tool_with_clear_message():
    with pytest.raises(AgentSchemaError, match="工具"):
        AgentPlan.from_dict({"intent": "查询", "need_tools": ["send_message"]})


def test_models_are_frozen():
    plan = AgentPlan.from_dict({"intent": "问候"})

    with pytest.raises(FrozenInstanceError):
        plan.intent = "已修改"


def test_decision_accepts_complete_valid_data_without_changing_strings():
    decision = AgentDecision.from_dict(valid_decision())

    assert decision == AgentDecision(
        intent="查询物流",
        confidence=0.9,
        need_tools=("get_tracking",),
        reply="正在为您查询物流信息。",
        reason="用户询问包裹进度",
        action="manual_review",
        missing_information=(),
    )
    assert tuple(field.name for field in fields(AgentDecision)) == (
        "intent",
        "confidence",
        "need_tools",
        "reply",
        "reason",
        "action",
        "missing_information",
    )


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"confidence": 1.01}, "confidence"),
        ({"confidence": True}, "confidence"),
        ({"action": "auto_send"}, "action"),
        ({"missing_information": "无"}, "missing_information"),
        ({"reply": 123}, "reply"),
    ],
)
def test_decision_rejects_invalid_field_values(overrides, message):
    with pytest.raises(AgentSchemaError, match=message):
        AgentDecision.from_dict(valid_decision(**overrides))


def test_decision_rejects_extra_fields():
    with pytest.raises(AgentSchemaError, match="额外字段"):
        AgentDecision.from_dict(valid_decision(unreviewed_payload="禁止"))


def test_decision_rejects_unknown_tool_with_clear_message():
    with pytest.raises(AgentSchemaError, match="工具"):
        AgentDecision.from_dict(valid_decision(need_tools=["send_message"]))
