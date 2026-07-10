"""process_all_api 干跑逻辑测试(用假 ErpApi, 不联网)。"""
import copy

from core.config_loader import load_config
from core import store_navigator

CFG = load_config("config.yaml")


class FakeApi:
    def __init__(self):
        self.sent = []

    def list_shops(self, size=300):
        return {"Ozon-1": 2, "Ozon-2": 0}      # 只 Ozon-1 有未读

    def list_conversations(self, shop, find_type, page=1, size=50):
        if shop == "Ozon-1" and find_type == "unread":
            return [{"chat_id": "c1"}]
        return []

    def get_messages(self, chat_id, shop):
        # 闭环话术(谢谢)→ 走固定回复, 不调 DeepSeek
        return [{"role": "customer", "original": "спасибо", "translation": None}]

    def get_order(self, chat_id, shop):
        return {"order_id": None, "status": None, "logistics": None,
                "products": [], "orders": []}

    def send_message(self, chat_id, shop, text):
        self.sent.append((chat_id, text))
        return {"status": 1}


def test_process_all_api_dry_run_no_send():
    cfg = copy.deepcopy(CFG)
    cfg["send"]["auto_send"] = False
    api = FakeApi()
    recs = []
    summary = store_navigator.process_all_api(api, cfg, recs.append)
    assert summary["sent"] == 0
    assert api.sent == []                       # 干跑绝不发送
    assert len(recs) == 1
    assert recs[0]["state"] == "已生成待人工确认"
    assert recs[0]["ai_reply"] == cfg["closing_reply"]
    assert recs[0]["conversation_id"] == "c1"


def test_process_all_api_only_unread_stores():
    cfg = copy.deepcopy(CFG)
    cfg["send"]["auto_send"] = False
    api = FakeApi()
    summary = store_navigator.process_all_api(api, cfg, lambda r: None)
    assert summary["stores"] == 1              # Ozon-2 无未读被过滤


def test_process_all_api_does_not_send_invalid_high_confidence_reply():
    cfg = copy.deepcopy(CFG)
    cfg["send"]["auto_send"] = True
    cfg["closing_reply"] = "Hello, customer."
    api = FakeApi()
    recs = []

    summary = store_navigator.process_all_api(api, cfg, recs.append)

    assert summary["sent"] == 0
    assert api.sent == []
    assert recs[0]["risk"] is True
    assert recs[0]["state"].startswith("需要人工处理(回复校验失败:")


class FreeFormFakeApi(FakeApi):
    def get_messages(self, chat_id, shop):
        return [{"role": "customer", "original": "\u0413\u0434\u0435 \u043f\u043e\u0441\u044b\u043b\u043a\u0430?", "translation": None}]


def test_process_all_api_rejects_wrong_auto_detected_reply_language(monkeypatch):
    cfg = copy.deepcopy(CFG)
    cfg["reply_language"] = ""
    cfg["send"]["auto_send"] = True
    api = FreeFormFakeApi()
    recs = []
    monkeypatch.setattr(store_navigator.ai_reply, "generate_reply", lambda *args: "Hello, customer.")

    summary = store_navigator.process_all_api(api, cfg, recs.append)

    assert summary["sent"] == 0
    assert api.sent == []
    assert recs[0]["risk"] is True
