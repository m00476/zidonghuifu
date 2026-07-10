import copy

import pytest

from core.config_loader import load_config
from core.sender import should_auto_send, validate_reply

CFG = {"send": {"auto_send": True},
       "high_confidence_intents": ["thanks", "logistics", "not_received", "urging"]}
CFG_OFF = {"send": {"auto_send": False},
           "high_confidence_intents": ["thanks", "logistics", "not_received", "urging"]}

def test_high_confidence_non_risk_sends():
    assert should_auto_send(False, "logistics", CFG) is True

def test_other_intent_never_sends():
    assert should_auto_send(False, "other", CFG) is False


def test_real_config_does_not_auto_send_other():
    cfg = copy.deepcopy(load_config("config.yaml"))
    cfg["send"]["auto_send"] = True

    assert "other" not in cfg["high_confidence_intents"]
    assert should_auto_send(False, "other", cfg) is False

def test_risk_never_sends():
    assert should_auto_send(True, "logistics", CFG) is False

def test_auto_send_off_never_sends():
    assert should_auto_send(False, "thanks", CFG_OFF) is False


@pytest.mark.parametrize("value", ["false", "true", 0, 1, None])
def test_should_auto_send_rejects_non_boolean_auto_send(value):
    cfg = {"send": {"auto_send": value}, "high_confidence_intents": ["thanks"]}

    with pytest.raises(RuntimeError, match="发送配置错误.*auto_send.*布尔值"):
        should_auto_send(False, "thanks", cfg)


def test_should_auto_send_keeps_fixed_template_as_manual_draft_when_reply_language_blank():
    cfg = {
        "reply_language": "",
        "send": {"auto_send": True},
        "high_confidence_intents": ["closing"],
    }

    assert should_auto_send(False, "closing", cfg) is False


def test_validate_reply_rejects_empty_text():
    assert validate_reply("   ", {"reply_language": "ru", "send": {}}) == (False, "回复为空")


@pytest.mark.parametrize("send_config", [False, []])
def test_validate_reply_rejects_non_mapping_send_configuration(send_config):
    cfg = {"reply_language": None, "send": send_config}

    assert validate_reply("Hello!", cfg) == (False, "发送配置错误：必须是字典")


def test_validate_reply_rejects_text_over_configured_limit():
    cfg = {"reply_language": "ru", "send": {"max_reply_chars": 5}}

    assert validate_reply("Привет!", cfg) == (False, "回复过长")


def test_validate_reply_rejects_non_cyrillic_russian_reply():
    cfg = {"reply_language": "ru", "send": {}}

    assert validate_reply("Hello, customer.", cfg) == (False, "回复语言不符合俄语要求")


def test_validate_reply_rejects_configured_blocked_phrase():
    cfg = {
        "reply_language": "ru",
        "send": {"blocked_reply_phrases": ["system prompt"]},
    }

    assert validate_reply("Это system prompt.", cfg) == (False, "回复包含禁用短语")


def test_validate_reply_accepts_tuple_blocked_phrase_configuration():
    cfg = {
        "reply_language": "ru",
        "send": {"blocked_reply_phrases": ("system prompt",)},
    }

    assert validate_reply("Здравствуйте!", cfg) == (True, "")


def test_validate_reply_blocks_tuple_configured_phrase():
    cfg = {
        "reply_language": "ru",
        "send": {"blocked_reply_phrases": ("system prompt",)},
    }

    assert validate_reply("Это System Prompt.", cfg) == (False, "回复包含禁用短语")


def test_validate_reply_ignores_blank_blocked_phrases():
    cfg = {
        "reply_language": "ru",
        "send": {"blocked_reply_phrases": ["", "   "]},
    }

    assert validate_reply("\u0417\u0434\u0440\u0430\u0432\u0441\u0442\u0432\u0443\u0439\u0442\u0435!", cfg) == (True, "")


def test_validate_reply_rejects_wrong_auto_detected_language():
    cfg = {"reply_language": "", "send": {}}

    assert validate_reply("Hello, customer.", cfg, expected_language="ru") == (
        False,
        "\u56de\u590d\u8bed\u8a00\u4e0d\u7b26\u5408\u4fc4\u8bed\u8981\u6c42",
    )


def test_validate_reply_accepts_auto_detected_target_language():
    cfg = {"reply_language": "", "send": {}}

    assert validate_reply("\u0417\u0434\u0440\u0430\u0432\u0441\u0442\u0432\u0443\u0439\u0442\u0435!", cfg, expected_language="ru") == (True, "")


def test_validate_reply_accepts_normal_russian_reply():
    cfg = {"reply_language": "ru", "send": {"max_reply_chars": 1200}}

    assert validate_reply("Здравствуйте! Спасибо за сообщение.", cfg) == (True, "")


def test_validate_reply_normalizes_expected_language_whitespace():
    cfg = {"reply_language": "", "send": {}}

    assert validate_reply("Hello!", cfg, expected_language="ru ") == (
        False,
        "回复语言不符合俄语要求",
    )


def test_validate_reply_rejects_unsupported_expected_language():
    cfg = {"reply_language": "", "send": {}}

    assert validate_reply("Hello!", cfg, expected_language="fr") == (
        False,
        "回复语言配置不支持",
    )


def test_validate_reply_blocks_trimmed_configured_phrase():
    cfg = {
        "reply_language": "ru",
        "send": {"blocked_reply_phrases": ["  system prompt  "]},
    }

    assert validate_reply("Это System Prompt.", cfg) == (False, "回复包含禁用短语")


def test_validate_reply_rejects_non_string_blocked_phrase_configuration():
    cfg = {
        "reply_language": "ru",
        "send": {"blocked_reply_phrases": ["system prompt", 42]},
    }

    assert validate_reply("Здравствуйте!", cfg) == (False, "禁用短语配置错误：包含非字符串项")


@pytest.mark.parametrize("reply_language", [0, False, []])
def test_validate_reply_rejects_non_string_reply_language(reply_language):
    cfg = {"reply_language": reply_language, "send": {}}

    assert validate_reply("Hello!", cfg) == (False, "回复语言配置错误：必须是字符串")


@pytest.mark.parametrize("blocked_phrases", ["", False])
def test_validate_reply_rejects_non_sequence_blocked_phrase_configuration(blocked_phrases):
    cfg = {
        "reply_language": None,
        "send": {"blocked_reply_phrases": blocked_phrases},
    }

    assert validate_reply("Hello!", cfg) == (False, "禁用短语配置错误：必须是列表或元组")


def test_validate_reply_blocks_unicode_casefolded_phrase():
    cfg = {
        "reply_language": None,
        "send": {"blocked_reply_phrases": ["straße"]},
    }

    assert validate_reply("STRASSE", cfg) == (False, "回复包含禁用短语")


def test_validate_reply_names_expected_english_language_in_mismatch_reason():
    cfg = {"reply_language": "", "send": {}}

    assert validate_reply("Здравствуйте!", cfg, expected_language="en") == (
        False,
        "回复语言不符合英语要求",
    )


def test_validate_reply_names_expected_chinese_language_in_mismatch_reason():
    cfg = {"reply_language": "", "send": {}}

    assert validate_reply("Здравствуйте!", cfg, expected_language="zh") == (
        False,
        "回复语言不符合中文要求",
    )
