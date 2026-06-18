from core.ai_reply import detect_language, classify_intent, pick_reply_language


def test_pick_reply_language_forced_overrides_detection():
    cfg = {"reply_language": "ru"}
    # 订单号/表情/英文都强制俄语
    assert pick_reply_language("0118496856-0210-1", cfg) == "ru"
    assert pick_reply_language("👍😊", cfg) == "ru"
    assert pick_reply_language("thank you", cfg) == "ru"


def test_pick_reply_language_falls_back_to_detection_when_unset():
    assert pick_reply_language("Where is my order?", {}) == "en"
    assert pick_reply_language("Спасибо", {"reply_language": None}) == "ru"
    assert pick_reply_language("你好", {"reply_language": ""}) == "zh"



def test_detect_russian():
    assert detect_language("Товара, который вы не доложили?") == "ru"

def test_detect_english():
    assert detect_language("Where is my order?") == "en"

def test_detect_chinese():
    assert detect_language("你好，请问发货了吗") == "zh"

def test_intent_thanks():
    assert classify_intent("Спасибо большое!") == "thanks"
    assert classify_intent("thank you") == "thanks"

def test_intent_logistics():
    # "在哪/物流到哪了"归 logistics(查轨迹); "когда придёт"(何时到)已改归 urging
    assert classify_intent("Где посылка?") == "logistics"
    assert classify_intent("Когда придёт посылка?") == "urging"

def test_intent_not_received():
    assert classify_intent("Я не получил товар") == "not_received"

def test_intent_other_default():
    assert classify_intent("Здравствуйте") == "other"

def test_intent_urging_russian():
    assert classify_intent("Сколько ещё ждать посылку?") == "urging"

def test_intent_urging_chinese():
    assert classify_intent("怎么还没发货，太慢了") == "urging"

def test_intent_urging_priority_over_logistics():
    assert classify_intent("когда же придёт, сколько ждать") == "urging"
