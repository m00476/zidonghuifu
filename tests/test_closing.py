from core.ai_reply import is_closing_message

CFG = {"closing_max_len": 12, "closing_keywords": [
    "спасибо", "спасибо большое", "спс", "ок", "хорошо", "заберу позже",
    "谢谢", "好的", "收到", "等会去取", "ok", "thanks", "thank you", "got it"]}

def test_closing_keyword_short():
    assert is_closing_message("спасибо", CFG) is True
    assert is_closing_message("Спасибо!", CFG) is True
    assert is_closing_message("ок", CFG) is True
    assert is_closing_message("好的", CFG) is True
    assert is_closing_message("thanks", CFG) is True

def test_closing_exact_keyword_over_maxlen():
    assert is_closing_message("спасибо большое", CFG) is True

def test_closing_pure_emoji():
    assert is_closing_message("🙏", CFG) is True
    assert is_closing_message("👍😊", CFG) is True

def test_question_is_not_closing():
    assert is_closing_message("спасибо, а где заказ?", CFG) is False
    assert is_closing_message("Где мой заказ?", CFG) is False
    assert is_closing_message("什么时候到？", CFG) is False

def test_long_sentence_not_closing():
    assert is_closing_message(
        "спасибо большое за вашу помощь и за очень быструю доставку моего товара", CFG) is False

def test_empty_not_closing():
    assert is_closing_message("", CFG) is False
    assert is_closing_message("   ", CFG) is False
