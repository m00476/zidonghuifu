from core.sender import reply_was_sent

def _msgs(seller_text):
    return [
        {"role": "customer", "time": "t", "original": "Где заказ?", "translation": None},
        {"role": "seller", "time": "t", "original": seller_text, "translation": None},
    ]

def test_verify_matches_sent_text():
    assert reply_was_sent(_msgs("Здравствуйте! Ваш заказ уже в пути."),
                          "Здравствуйте! Ваш заказ уже в пути.") is True

def test_verify_matches_with_whitespace_differences():
    assert reply_was_sent(_msgs("Здравствуйте!  Ваш  заказ  в пути"),
                          "Здравствуйте! Ваш заказ в пути") is True

def test_verify_fails_when_last_seller_differs():
    assert reply_was_sent(_msgs("совсем другой текст ответа здесь"),
                          "Здравствуйте! Ваш заказ уже в пути.") is False

def test_verify_fails_when_no_seller_bubble():
    msgs = [{"role": "customer", "time": "t", "original": "x", "translation": None}]
    assert reply_was_sent(msgs, "anything") is False
