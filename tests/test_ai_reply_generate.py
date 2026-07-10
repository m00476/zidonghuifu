import requests
import pytest

import core.ai_reply as ai

def test_build_prompt_includes_order_and_language():
    order = {"order_id": "06855428-0282-1", "status": "delivered",
             "logistics": "Check Logistics Detail", "products": [{"name": "Box"}]}
    prompt = ai.build_prompt("Где мой заказ?", order, target_lang="ru", intent="logistics")
    assert "06855428-0282-1" in prompt
    assert "delivered" in prompt
    assert "俄语" in prompt   # 强制语言名称出现在 prompt 里
    assert "Ozon 客服" in prompt   # 结尾引导改为咨询 Ozon 客服

def test_generate_reply_calls_deepseek(monkeypatch):
    class FakeResp:
        status_code = 200
        def raise_for_status(self): pass
        def json(self):
            return {"choices": [{"message": {"content": "Здравствуйте! Ваш заказ доставлен."}}]}
    captured = {}
    def fake_post(url, **kwargs):
        captured["url"] = url
        captured["json"] = kwargs.get("json")
        return FakeResp()
    monkeypatch.setattr(ai.requests, "post", fake_post)
    cfg = {"base_url": "https://api.deepseek.com/chat/completions",
           "model": "deepseek-chat", "api_key_env": "DEEPSEEK_API_KEY",
           "temperature": 0.7, "timeout_s": 30}
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-test")
    reply = ai.generate_reply("Где мой заказ?", {"order_id": "X", "status": "delivered", "products": []},
                              target_lang="ru", intent="logistics", deepseek_cfg=cfg)
    assert "доставлен" in reply
    assert captured["json"]["model"] == "deepseek-chat"


def test_translate_text_calls_deepseek(monkeypatch):
    class FakeResp:
        def raise_for_status(self): pass
        def json(self): return {"choices": [{"message": {"content": "你好"}}]}
    captured = {}
    def fake_post(url, **kwargs):
        captured["json"] = kwargs.get("json")
        return FakeResp()
    monkeypatch.setattr(ai.requests, "post", fake_post)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-test")
    cfg = {"base_url": "https://api.deepseek.com/chat/completions",
           "model": "deepseek-chat", "api_key_env": "DEEPSEEK_API_KEY", "timeout_s": 30}
    assert ai.translate_text("Привет", cfg) == "你好"
    assert ai.translate_text("", cfg) == ""        # 空文本不调用
    assert captured["json"]["temperature"] == 0    # 翻译用确定性温度
def test_generate_reply_retries_transient_deepseek_failure(monkeypatch):
    class FakeResp:
        def raise_for_status(self): pass
        def json(self):
            return {"choices": [{"message": {"content": "retry success"}}]}

    attempts = {"count": 0}

    def fake_post(*args, **kwargs):
        attempts["count"] += 1
        if attempts["count"] == 1:
            raise requests.Timeout("temporary timeout")
        return FakeResp()

    monkeypatch.setattr(ai.requests, "post", fake_post)
    monkeypatch.setattr(ai.time, "sleep", lambda *_: None)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-test")
    cfg = {
        "base_url": "https://api.deepseek.com/chat/completions",
        "model": "deepseek-chat",
        "api_key_env": "DEEPSEEK_API_KEY",
        "temperature": 0.7,
        "timeout_s": 30,
        "max_retries": 2,
        "retry_delay_s": 0,
    }

    reply = ai.generate_reply("Where is it?", {"order_id": "X", "products": []}, "ru", "logistics", cfg)

    assert reply == "retry success"
    assert attempts["count"] == 2


@pytest.mark.parametrize("payload", [
    {},
    {"choices": []},
    {"choices": [{}]},
    {"choices": [{"message": {"content": None}}]},
])
def test_generate_reply_sanitizes_malformed_deepseek_payload(monkeypatch, payload):
    class FakeResp:
        def raise_for_status(self):
            pass

        def json(self):
            return payload

    monkeypatch.setattr(ai.requests, "post", lambda *args, **kwargs: FakeResp())
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-secret")
    cfg = {
        "base_url": "https://api.deepseek.com/chat/completions",
        "model": "deepseek-chat",
        "api_key_env": "DEEPSEEK_API_KEY",
        "timeout_s": 30,
    }

    with pytest.raises(RuntimeError, match="DeepSeek") as exc_info:
        ai.generate_reply("Where is it?", {"order_id": "X", "products": []}, "ru", "logistics", cfg)

    assert "KeyError" not in str(exc_info.value)
    assert "sk-secret" not in str(exc_info.value)
