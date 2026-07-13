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


def test_plan_rejects_extra_fields():
    with pytest.raises(AgentSchemaError, match="额外字段"):
        AgentPlan.from_dict({"intent": "查询", "unreviewed_payload": "禁止"})


@pytest.mark.parametrize(
    "data",
    [
        [],
        {"intent": 1},
        {"intent": "查询", "need_tools": "get_order"},
        {"intent": "查询", "need_tools": ["get_order", 1]},
    ],
)
def test_plan_rejects_invalid_input_types(data):
    with pytest.raises(AgentSchemaError):
        AgentPlan.from_dict(data)


def test_models_are_frozen():
    plan = AgentPlan.from_dict({"intent": "问候"})

    with pytest.raises(FrozenInstanceError):
        plan.intent = "已修改"


def test_plan_direct_constructor_rejects_unknown_tool():
    with pytest.raises(AgentSchemaError, match="工具"):
        AgentPlan(intent="查询", need_tools=("send_message",))


def test_plan_direct_constructor_converts_tool_list_to_tuple():
    tools = ["get_order"]
    plan = AgentPlan(intent="查询", need_tools=tools)
    tools.append("get_tracking")

    assert plan.need_tools == ("get_order",)


def test_decision_is_frozen():
    decision = AgentDecision.from_dict(valid_decision())

    with pytest.raises(FrozenInstanceError):
        decision.reply = "已修改"


def test_decision_direct_constructor_rejects_unknown_action():
    with pytest.raises(AgentSchemaError, match="action"):
        AgentDecision(
            intent="查询",
            confidence=0.9,
            need_tools=("get_tracking",),
            reply="回复",
            reason="原因",
            action="auto_send",
            missing_information=(),
        )


def test_decision_direct_constructor_converts_lists_to_tuples():
    tools = ["get_tracking"]
    missing_information = ["订单号"]
    decision = AgentDecision(
        intent="查询",
        confidence=0.9,
        need_tools=tools,
        reply="回复",
        reason="原因",
        action="manual_review",
        missing_information=missing_information,
    )
    tools.append("get_order")
    missing_information.append("收件人")

    assert decision.need_tools == ("get_tracking",)
    assert decision.missing_information == ("订单号",)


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


@pytest.mark.parametrize(
    "data",
    [
        [],
        {},
        valid_decision(need_tools=()),
        valid_decision(intent=1),
        valid_decision(reason=1),
        valid_decision(confidence=-0.01),
    ],
)
def test_decision_rejects_missing_or_invalid_boundary_values(data):
    with pytest.raises(AgentSchemaError):
        AgentDecision.from_dict(data)
