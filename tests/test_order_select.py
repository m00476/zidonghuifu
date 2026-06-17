from pathlib import Path

from core.order_reader import (parse_order_panel, select_order,
                               extract_order_ids)

MULTI = Path("tests/fixtures/order_panel_multi.html").read_text(encoding="utf-8")
SINGLE = Path("tests/fixtures/order_panel.html").read_text(encoding="utf-8")


def test_parse_multi_returns_two_orders():
    p = parse_order_panel(MULTI)
    assert len(p["orders"]) == 2
    assert p["orders"][0]["order_id"] == "98139427-0081-1"
    assert p["orders"][0]["status"] == "delivering"
    assert p["orders"][1]["order_id"] == "98139427-0085-1"
    assert p["orders"][1]["status"] == "delivered"
    # 顶层字段向后兼容 = 第一个订单
    assert p["order_id"] == "98139427-0081-1"
    assert p["total_orders"] == "2"


def test_parse_multi_products_not_mixed():
    p = parse_order_panel(MULTI)
    assert len(p["orders"][0]["products"]) == 1
    assert len(p["orders"][1]["products"]) == 1


def test_extract_order_ids():
    assert extract_order_ids("98139427-0085-1, 你好!我想取消订单") == ["98139427-0085-1"]
    assert extract_order_ids("没有订单号的消息") == []


def test_select_order_matches_referenced_id():
    p = parse_order_panel(MULTI)
    chosen = select_order(p, "98139427-0085-1, 你好!我想取消订单")
    assert chosen["order_id"] == "98139427-0085-1"
    assert chosen["status"] == "delivered"


def test_select_order_defaults_to_first_when_no_id():
    p = parse_order_panel(MULTI)
    chosen = select_order(p, "你好，我想取消订单")
    assert chosen["order_id"] == "98139427-0081-1"


def test_select_order_single_order_backward_compat():
    p = parse_order_panel(SINGLE)
    chosen = select_order(p, "随便问问")
    assert chosen["order_id"] == "06855428-0282-1"
    assert len(chosen["products"]) == 3
