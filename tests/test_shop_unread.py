from core.shop_unread import parse_shop_unread

# 真实接口结构: {"status":1,"results":{"count":N,"results":[{"name":..,"unread":N}]}}
SAMPLE = {
    "status": 1, "msg": "ok",
    "results": {"count": 3, "results": [
        {"name": "Ozon-803", "unread": 2},
        {"name": "Ozon-819", "unread": 0},
        {"name": "Ozon-817", "unread": 5},
    ]},
}


def test_parse_extracts_name_unread_map():
    m = parse_shop_unread(SAMPLE)
    assert m == {"Ozon-803": 2, "Ozon-819": 0, "Ozon-817": 5}


def test_parse_missing_unread_defaults_zero():
    data = {"results": {"results": [{"name": "Ozon-900"}]}}
    assert parse_shop_unread(data) == {"Ozon-900": 0}


def test_parse_malformed_returns_empty():
    assert parse_shop_unread({}) == {}
    assert parse_shop_unread({"results": None}) == {}
    assert parse_shop_unread(None) == {}
