from pathlib import Path

from core.config_loader import load_config
from core.order_reader import parse_order_panel
from core.store_navigator import _determine_reply

CFG = load_config("config.yaml")
MULTI = parse_order_panel(
    Path("tests/fixtures/order_panel_multi.html").read_text(encoding="utf-8"))
SINGLE = parse_order_panel(
    Path("tests/fixtures/order_panel.html").read_text(encoding="utf-8"))


def _multi():
    # 每次拷贝, 避免 _determine_reply 修改原 dict
    return parse_order_panel(
        Path("tests/fixtures/order_panel_multi.html").read_text(encoding="utf-8"))


def test_multi_cancel_without_id_asks_order_id():
    intent, reply = _determine_reply("Хочу отменить заказ", _multi(), CFG)
    assert intent == "ask_order_id"
    assert reply == CFG["ask_order_id_reply"]


def test_multi_cancel_with_id_uses_that_order():
    # -0085-1 是 delivered(已发货) → 走 cancel_order 且为"无法取消"话术
    intent, reply = _determine_reply(
        "98139427-0085-1 хочу отменить заказ", _multi(), CFG)
    assert intent == "cancel_order"
    assert reply == CFG["cancel_reply_shipped"]


def test_multi_logistics_without_id_asks_order_id():
    intent, reply = _determine_reply("Где посылка?", _multi(), CFG)
    assert intent == "ask_order_id"


def test_multi_product_inquiry_without_id_asks_order_id():
    intent, reply = _determine_reply("Что это за товар?", _multi(), CFG)
    assert intent == "ask_order_id"


def test_multi_change_address_does_not_ask_id():
    # 改地址与具体订单无关, 多订单也直接固定回复
    intent, reply = _determine_reply("Хочу изменить адрес", _multi(), CFG)
    assert intent == "change_address"


def test_single_order_cancel_no_ask():
    # 单订单无需反问, 直接按状态回复
    import copy
    intent, reply = _determine_reply("Хочу отменить заказ", copy.deepcopy(SINGLE), CFG)
    assert intent == "cancel_order"


def test_urging_when_arrive_fixed_reply():
    # 问"什么时候到"归催促 → 固定时效话术, 不查轨迹不调DeepSeek
    intent, reply = _determine_reply("Когда придёт мой заказ?", _multi(), CFG)
    assert intent == "urging"
    assert reply == CFG["urging_reply"]


def test_urging_too_slow_fixed_reply():
    import copy
    intent, reply = _determine_reply("Почему так долго?", copy.deepcopy(SINGLE), CFG)
    assert intent == "urging"
    assert reply == CFG["urging_reply"]


def test_urging_multi_no_id_still_fixed_reply():
    # 催促话术内容通用, 多订单未指明也直接固定回复(不反问订单号)
    intent, reply = _determine_reply("什么时候到啊太慢了", _multi(), CFG)
    assert intent == "urging"


def test_extend_pickup_russian_fixed_reply():
    import copy
    intent, reply = _determine_reply(
        "Можно ли продлить срок хранения?", copy.deepcopy(SINGLE), CFG)
    assert intent == "extend_pickup"
    assert reply == CFG["extend_pickup_reply"]


def test_extend_pickup_chinese_fixed_reply():
    import copy
    intent, reply = _determine_reply("能延长待取时间吗", copy.deepcopy(SINGLE), CFG)
    assert intent == "extend_pickup"


def test_extend_pickup_multi_no_ask():
    # 通用话术, 多订单也不反问订单号
    intent, reply = _determine_reply("能不能多放几天再取", _multi(), CFG)
    assert intent == "extend_pickup"
