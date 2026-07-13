from dataclasses import dataclass
from typing import Any


ALLOWED_TOOLS = frozenset(
    {"get_conversation_context", "get_order", "get_tracking", "select_order"}
)
ALLOWED_ACTIONS = frozenset({"manual_review", "escalate"})


class AgentSchemaError(ValueError):
    """Agent 输出不符合受控 JSON 结构时抛出。"""


def _require_dict(data: Any) -> dict[str, Any]:
    if type(data) is not dict:
        raise AgentSchemaError("输出必须是 JSON 对象")
    return data


def _require_string(data: dict[str, Any], field: str) -> str:
    return _validate_string(data.get(field), field)


def _validate_string(value: Any, field: str) -> str:
    if type(value) is not str:
        raise AgentSchemaError(f"字段 {field} 必须是字符串")
    return value


def _require_string_list(data: dict[str, Any], field: str) -> tuple[str, ...]:
    value = data.get(field)
    if type(value) is not list:
        raise AgentSchemaError(f"字段 {field} 必须是字符串列表")
    return _normalize_string_sequence(value, field)


def _normalize_string_sequence(value: Any, field: str) -> tuple[str, ...]:
    if type(value) not in (list, tuple) or any(type(item) is not str for item in value):
        raise AgentSchemaError(f"字段 {field} 必须是字符串列表")
    return tuple(value)


def _validate_tools(tools: tuple[str, ...]) -> None:
    unknown_tools = set(tools) - ALLOWED_TOOLS
    if unknown_tools:
        raise AgentSchemaError(f"存在未允许的工具: {sorted(unknown_tools)!r}")


def _validate_confidence(value: Any) -> float | int:
    if type(value) not in (int, float) or not 0 <= value <= 1:
        raise AgentSchemaError("字段 confidence 必须是 0 到 1 之间的数字")
    return value


@dataclass(frozen=True)
class AgentPlan:
    intent: str
    need_tools: tuple[str, ...]

    def __post_init__(self) -> None:
        _validate_string(self.intent, "intent")
        need_tools = _normalize_string_sequence(self.need_tools, "need_tools")
        _validate_tools(need_tools)
        object.__setattr__(self, "need_tools", need_tools)

    @classmethod
    def from_dict(cls, data: Any) -> "AgentPlan":
        data = _require_dict(data)
        extra_fields = set(data) - {"intent", "need_tools"}
        if extra_fields:
            raise AgentSchemaError(f"存在额外字段: {sorted(extra_fields)!r}")
        intent = _require_string(data, "intent")
        if "need_tools" not in data:
            need_tools = ()
        else:
            need_tools = _require_string_list(data, "need_tools")
        return cls(intent=intent, need_tools=need_tools)


@dataclass(frozen=True)
class AgentDecision:
    intent: str
    confidence: float | int
    need_tools: tuple[str, ...]
    reply: str
    reason: str
    action: str
    missing_information: tuple[str, ...]

    def __post_init__(self) -> None:
        _validate_string(self.intent, "intent")
        _validate_confidence(self.confidence)
        need_tools = _normalize_string_sequence(self.need_tools, "need_tools")
        _validate_tools(need_tools)
        _validate_string(self.reply, "reply")
        _validate_string(self.reason, "reason")
        _validate_string(self.action, "action")
        if self.action not in ALLOWED_ACTIONS:
            raise AgentSchemaError(f"字段 action 不在允许的操作范围内: {self.action!r}")
        missing_information = _normalize_string_sequence(
            self.missing_information, "missing_information"
        )
        object.__setattr__(self, "need_tools", need_tools)
        object.__setattr__(self, "missing_information", missing_information)

    @classmethod
    def from_dict(cls, data: Any) -> "AgentDecision":
        data = _require_dict(data)
        expected_fields = {
            "intent",
            "confidence",
            "need_tools",
            "reply",
            "reason",
            "action",
            "missing_information",
        }
        actual_fields = set(data)
        missing_fields = expected_fields - actual_fields
        extra_fields = actual_fields - expected_fields
        if missing_fields:
            raise AgentSchemaError(f"缺少必填字段: {sorted(missing_fields)!r}")
        if extra_fields:
            raise AgentSchemaError(f"存在额外字段: {sorted(extra_fields)!r}")

        need_tools = _require_string_list(data, "need_tools")
        action = _require_string(data, "action")

        return cls(
            intent=_require_string(data, "intent"),
            confidence=data["confidence"],
            need_tools=need_tools,
            reply=_require_string(data, "reply"),
            reason=_require_string(data, "reason"),
            action=action,
            missing_information=_require_string_list(data, "missing_information"),
        )
