from core.ai_reply import detect_language, classify_intent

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
    assert classify_intent("Когда придёт посылка?") == "logistics"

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
