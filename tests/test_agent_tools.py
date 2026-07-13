import copy
import json

import pytest

from core.agent_tools import AgentToolError, AgentTools


def test_get_order_returns_only_minimal_copied_fields():
    order = {
        "order_id": "1",
        "status": "shipped",
        "logistics": {"carrier": "DHL"},
        "products": [
            {
                "name": "Widget",
                "product_id": "p-1",
                "sku": "red",
                "price": 12.5,
                "qty": 2,
                "supplier_cost": 4,
            }
        ],
        "secret": "must not leak",
    }

    result = AgentTools(messages=[], order=order).call("get_order", {})

    assert result == {
        "order_id": "1",
        "status": "shipped",
        "logistics": {"carrier": "DHL"},
        "products": [
            {"name": "Widget", "product_id": "p-1", "sku": "red", "price": 12.5, "qty": 2}
        ],
    }
    assert result is not order
    assert result["products"][0] is not order["products"][0]
    result["logistics"]["carrier"] = "changed"
    assert order["logistics"]["carrier"] == "DHL"


def test_get_order_uses_empty_minimal_defaults():
    result = AgentTools(messages=[], order={"order_id": "1", "secret": "x"}).call("get_order", {})

    assert result == {"order_id": "1", "status": None, "logistics": None, "products": []}


def test_conversation_context_uses_last_ten_text_messages_truncated_to_2000():
    messages = [
        {"role": "customer", "text": f"old-{index}", "secret": "x"}
        for index in range(3)
    ] + [
        {"role": "seller", "text": f"message-{index}", "translation": "private"}
        for index in range(10)
    ] + [{"role": "customer", "original": "not text"}, "not a message"]
    messages[3]["text"] = "x" * 2001

    result = AgentTools(messages=messages, order={}).call("get_conversation_context", {})

    assert result == {
        "messages": [
            {"role": "seller", "text": "x" * 2000},
            *[{"role": "seller", "text": f"message-{index}"} for index in range(1, 10)],
        ]
    }


def test_select_order_matches_order_id_exactly_and_returns_minimal_fields():
    order = {
        "orders": [
            {"order_id": "12", "status": "first", "secret": "x"},
            {
                "order_id": "123",
                "status": "selected",
                "logistics": "in transit",
                "products": [{"name": "Widget", "product_id": "p-1", "sku": "s", "price": 4, "qty": 1, "secret": "x"}],
            },
        ]
    }

    result = AgentTools(messages=[], order=order).call("select_order", {"order_id": "123"})

    assert result == {
        "order_id": "123",
        "status": "selected",
        "logistics": "in transit",
        "products": [{"name": "Widget", "product_id": "p-1", "sku": "s", "price": 4, "qty": 1}],
    }


@pytest.mark.parametrize("args", [{}, {"order_id": ""}, {"order_id": 123}])
def test_select_order_requires_nonempty_string_order_id(args):
    with pytest.raises(AgentToolError, match="order_id"):
        AgentTools([], {"orders": []}).call("select_order", args)


@pytest.mark.parametrize("url", ["http://example.test/order/1", "https://example.test/order/1"])
def test_select_order_rejects_url_order_id(url):
    with pytest.raises(AgentToolError, match="order_id"):
        AgentTools([], {"orders": []}).call("select_order", {"order_id": url})


def test_select_order_returns_empty_minimal_fields_when_id_is_not_present():
    result = AgentTools([], {"orders": [{"order_id": "123"}]}).call("select_order", {"order_id": "12"})

    assert result == {"order_id": None, "status": None, "logistics": None, "products": []}


def test_call_rejects_unknown_tool_and_non_dict_args():
    tools = AgentTools([], {})

    with pytest.raises(AgentToolError, match="不允许"):
        tools.call("send_message", {})
    with pytest.raises(AgentToolError, match="args"):
        tools.call("get_order", [])
    with pytest.raises(AgentToolError, match="参数"):
        tools.call("get_order", {"url": "https://example.test"})


def test_get_tracking_returns_sanitized_unavailable_result_without_reader_or_on_failure():
    unavailable = AgentTools([], {}).call("get_tracking", {})
    failed = AgentTools([], {}, tracking_reader=lambda: (_ for _ in ()).throw(RuntimeError("secret failure"))).call(
        "get_tracking", {}
    )

    assert unavailable == {"available": False, "reason": "物流详情不可用"}
    assert failed == {"available": False, "reason": "物流详情不可用"}
    assert "secret failure" not in failed["reason"]


def test_get_tracking_returns_json_safe_copy_without_mutating_inputs():
    tracking = {"available": True, "events": [{"status": "moving"}], "private": {"token": "x"}}
    order = {"order_id": "1"}
    messages = [{"role": "customer", "text": "hello"}]
    args = {}
    before = copy.deepcopy((tracking, order, messages, args))

    result = AgentTools(messages, order, tracking_reader=lambda: tracking).call("get_tracking", args)

    assert result == tracking
    assert result is not tracking
    assert result["events"] is not tracking["events"]
    json.dumps(result, ensure_ascii=False)
    assert (tracking, order, messages, args) == before
