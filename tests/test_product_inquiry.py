from core.ai_reply import is_product_inquiry, make_product_reply

CFG = {"product_inquiry_keywords": [
    "что это", "что за товар", "что в посылке", "что за предмет", "что за вещь", "это что",
    "what is this", "what's in", "what item",
    "这是什么", "什么东西", "什么包裹"]}

def test_russian_what_is_this():
    assert is_product_inquiry("что это за товар?", CFG) is True
    assert is_product_inquiry("Что это?", CFG) is True
    assert is_product_inquiry("что в посылке", CFG) is True

def test_english_what_is_this():
    assert is_product_inquiry("what is this?", CFG) is True
    assert is_product_inquiry("What item did I order?", CFG) is True

def test_chinese_what_is_this():
    assert is_product_inquiry("这是什么东西", CFG) is True
    assert is_product_inquiry("什么包裹", CFG) is True

def test_unrelated_not_product_inquiry():
    assert is_product_inquiry("где мой заказ?", CFG) is False
    assert is_product_inquiry("спасибо", CFG) is False
    assert is_product_inquiry("когда доставят?", CFG) is False

def test_empty_not_product_inquiry():
    assert is_product_inquiry("", CFG) is False


def test_make_product_reply_single():
    order = {"products": [{"name": "Мини кошелек-картхолдер женский"}]}
    r = make_product_reply(order)
    assert r.startswith("Это Мини кошелек-картхолдер женский")
    assert "свяжитесь со мной" in r

def test_make_product_reply_dedup():
    order = {"products": [{"name": "Коробка"}, {"name": "Коробка"}, {"name": "Коробка"}]}
    r = make_product_reply(order)
    assert r.count("Коробка") == 1

def test_make_product_reply_no_products_returns_none():
    assert make_product_reply({}) is None
    assert make_product_reply({"products": []}) is None
