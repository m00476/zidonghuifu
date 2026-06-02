from pathlib import Path
from core.order_reader import parse_order_panel

HTML = Path("tests/fixtures/order_panel.html").read_text(encoding="utf-8")

def test_parse_order_basic_fields():
    o = parse_order_panel(HTML)
    assert o["order_id"] == "06855428-0282-1"
    assert o["status"] == "delivered"
    assert o["order_time"] == "2026-05-01 17:12:53"
    assert o["shipment_date"] == "2026-05-08 17:00:00"
    assert o["logistics"] == "Check Logistics Detail"
    assert o["total_orders"] == "1"

def test_parse_order_products():
    o = parse_order_panel(HTML)
    assert len(o["products"]) == 3
    p = o["products"][0]
    assert p["name"] == "Коробка для приправ для перца"
    assert p["product_id"] == "3268077734"
    assert p["sku"] == "KDHG5942-YL@#Ozon-817"
    assert p["qty"] == "1 件"
    assert "21.8400CNY" in p["price"]

def test_parse_order_empty_html_returns_empty_dict():
    o = parse_order_panel("<div class='orderDatas'></div>")
    assert o["order_id"] is None
    assert o["products"] == []
