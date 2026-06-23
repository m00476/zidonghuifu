from core.sender import reply_was_sent, seller_message_count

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


def test_counts_only_seller_messages_with_text():
    msgs = [
        {"role": "customer", "time": "t", "original": "x", "translation": None},
        {"role": "seller", "time": "t", "original": "old", "translation": None},
        {"role": "seller", "time": "t", "original": "", "translation": None},
    ]

    assert seller_message_count(msgs) == 1


def test_verify_requires_new_seller_message_when_previous_count_given():
    before = _msgs("袟写褉邪胁褋褌胁褍泄褌械! 袙邪褕 蟹邪泻邪蟹 褍卸械 胁 锌褍褌懈.")

    assert reply_was_sent(
        before,
        "袟写褉邪胁褋褌胁褍泄褌械! 袙邪褕 蟹邪泻邪蟹 褍卸械 胁 锌褍褌懈.",
        previous_seller_count=1,
    ) is False


def test_verify_accepts_matching_new_seller_message():
    msgs = _msgs("old reply")
    msgs.append({"role": "seller", "time": "t2", "original": "new reply content", "translation": None})

    assert reply_was_sent(msgs, "new reply content", previous_seller_count=1) is True
