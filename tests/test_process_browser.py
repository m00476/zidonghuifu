import copy

from core.config_loader import load_config
from core import store_navigator


CFG = load_config("config.yaml")


class FakeSession:
    def __init__(self):
        self.page = object()
        self.screenshots = []

    def screenshot(self, name):
        self.screenshots.append(name)


class FakeReader:
    def __init__(self):
        self.filled = []
        self._listed = False

    def select_shop(self, shop):
        return True

    def switch_tab(self, tab):
        pass

    def list_conversation_ids(self):
        if self._listed:
            return []
        self._listed = True
        return ["c1"]

    def open_conversation_by_id(self, cid):
        return True

    def read_last_customer_message(self):
        return {"original": "\u0421\u043f\u0430\u0441\u0438\u0431\u043e"}

    def read_order(self):
        return {"order_id": None, "status": None, "logistics": None, "products": [], "orders": []}

    def fill_reply(self, reply):
        self.filled.append(reply)


def _run_browser_flow(monkeypatch, cfg):
    monkeypatch.setattr(store_navigator, "list_unread_stores", lambda session, cfg: ["Ozon-1"])
    session = FakeSession()
    reader = FakeReader()
    recs = []

    summary = store_navigator.process_all(session, reader, cfg, recs.append)

    return summary, reader, recs


def test_browser_auto_send_invalid_reply_is_not_filled(monkeypatch):
    cfg = copy.deepcopy(CFG)
    cfg["send"]["auto_send"] = True
    cfg["closing_reply"] = "Hello, customer."
    sent = []
    monkeypatch.setattr(
        store_navigator.sender_mod,
        "send_reply",
        lambda *args: sent.append(args) or {"sent": True, "verified": True, "error": None},
    )

    summary, reader, recs = _run_browser_flow(monkeypatch, cfg)

    assert summary["sent"] == 0
    assert reader.filled == []
    assert sent == []
    assert recs[0]["risk"] is True


def test_browser_manual_review_still_fills_invalid_draft(monkeypatch):
    cfg = copy.deepcopy(CFG)
    cfg["send"]["auto_send"] = False
    cfg["closing_reply"] = "Hello, customer."

    summary, reader, recs = _run_browser_flow(monkeypatch, cfg)

    assert summary["sent"] == 0
    assert reader.filled == ["Hello, customer."]
    assert recs[0]["risk"] is False
    assert recs[0]["state"] == "\u5df2\u586b\u5145\u5f85\u4eba\u5de5\u786e\u8ba4"


def test_browser_auto_send_valid_reply_fills_then_sends(monkeypatch):
    cfg = copy.deepcopy(CFG)
    cfg["send"]["auto_send"] = True
    sent = []
    monkeypatch.setattr(
        store_navigator.sender_mod,
        "send_reply",
        lambda *args: sent.append(args) or {"sent": True, "verified": True, "error": None},
    )

    summary, reader, recs = _run_browser_flow(monkeypatch, cfg)

    assert summary["sent"] == 1
    assert reader.filled == [cfg["closing_reply"]]
    assert sent and sent[0][2] == cfg["closing_reply"]
    assert recs[0]["sent"] is True


def test_browser_auto_send_keeps_fixed_template_as_draft_when_language_is_auto_detected(monkeypatch):
    cfg = copy.deepcopy(CFG)
    cfg["reply_language"] = ""
    cfg["send"]["auto_send"] = True
    cfg["closing_reply"] = "Спасибо за сообщение."
    sent = []
    monkeypatch.setattr(
        store_navigator.sender_mod,
        "send_reply",
        lambda *args: sent.append(args) or {"sent": True, "verified": True, "error": None},
    )

    monkeypatch.setattr(FakeReader, "read_last_customer_message", lambda self: {"original": "Thank you"})

    summary, reader, recs = _run_browser_flow(monkeypatch, cfg)

    assert summary["sent"] == 0
    assert reader.filled == ["Спасибо за сообщение."]
    assert sent == []
    assert recs[0]["sent"] is False
    assert recs[0]["state"] == "已填充待人工确认"
