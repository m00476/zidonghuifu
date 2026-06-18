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
