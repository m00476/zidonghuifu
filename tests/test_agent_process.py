"""Browser-only Agent review integration tests."""

import copy
from types import SimpleNamespace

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
    def __init__(self, text="\u0421\u043f\u0430\u0441\u0438\u0431\u043e"):
        self.text = text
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

    def open_conversation_by_id(self, conversation_id):
        return True

    def read_last_customer_message(self):
        return {"original": self.text}

    def read_order(self):
        return {
            "order_id": "O-1",
            "status": "shipped",
            "logistics": "in transit",
            "products": [],
            "orders": [],
        }

    def fill_reply(self, reply):
        self.filled.append(reply)


class FakeApi:
    def list_shops(self, size=300):
        return {"Ozon-1": 1}

    def list_conversations(self, shop, find_type, page=1, size=50):
        return [{"chat_id": "c1"}] if page == 1 else []

    def get_messages(self, chat_id, shop):
        return [{"role": "customer", "original": "\u0421\u043f\u0430\u0441\u0438\u0431\u043e", "translation": None}]

    def get_order(self, chat_id, shop):
        return {"order_id": "O-1", "status": "shipped", "logistics": "in transit", "products": [], "orders": []}


def _agent_result(reply="Agent draft", *, can_fill_draft=True, error_category=None):
    decision = None
    if error_category is None:
        decision = SimpleNamespace(
            intent="logistics",
            confidence=0.93,
            reply=reply,
            action="manual_review",
        )
    return SimpleNamespace(
        decision=decision,
        tools_called=("get_order",),
        latency_ms=17,
        error_category=error_category,
        can_fill_draft=can_fill_draft,
    )


def _browser_cfg(mode="shadow", *, fallback_to_rules=True):
    cfg = copy.deepcopy(CFG)
    cfg["send"]["auto_send"] = False
    cfg["agent"].update(enabled=True, mode=mode, fallback_to_rules=fallback_to_rules)
    return cfg


def _run_browser(monkeypatch, cfg, reader=None):
    monkeypatch.setattr(store_navigator, "list_unread_stores", lambda session, config: ["Ozon-1"])
    session = FakeSession()
    reader = reader or FakeReader()
    records = []

    summary = store_navigator.process_all(session, reader, cfg, records.append)

    return summary, reader, records


def test_shadow_mode_records_agent_decision_but_keeps_rule_reply(monkeypatch):
    cfg = _browser_cfg("shadow")
    calls = []
    result = _agent_result("Agent draft")
    monkeypatch.setattr(
        store_navigator,
        "_run_agent",
        lambda text, order, config, reader: calls.append((text, order["order_id"])) or result,
        raising=False,
    )

    summary, reader, records = _run_browser(monkeypatch, cfg)

    assert summary["sent"] == 0
    assert calls == [("\u0421\u043f\u0430\u0441\u0438\u0431\u043e", "O-1")]
    assert reader.filled == [cfg["closing_reply"]]
    assert records[0]["ai_reply"] == cfg["closing_reply"]
    assert records[0]["agent_intent"] == "logistics"
    assert records[0]["agent_confidence"] == 0.93
    assert records[0]["agent_reply"] == "Agent draft"
    assert records[0]["agent_action"] == "manual_review"
    assert records[0]["agent_error_category"] is None
    assert records[0]["agent_tools"] == "get_order"
    assert records[0]["agent_latency_ms"] == 17


def test_manual_mode_fills_valid_agent_draft_without_send_path(monkeypatch):
    cfg = _browser_cfg("manual")
    result = _agent_result("Agent draft")
    monkeypatch.setattr(store_navigator, "_run_agent", lambda *args: result, raising=False)
    monkeypatch.setattr(store_navigator.sender_mod, "validate_reply", lambda *args: (True, ""))
    monkeypatch.setattr(
        store_navigator.sender_mod,
        "should_auto_send",
        lambda *args: (_ for _ in ()).throw(AssertionError("manual Agent must not use should_auto_send")),
    )
    monkeypatch.setattr(
        store_navigator.sender_mod,
        "send_reply",
        lambda *args: (_ for _ in ()).throw(AssertionError("manual Agent must not send")),
    )

    summary, reader, records = _run_browser(monkeypatch, cfg)

    assert summary["sent"] == 0
    assert reader.filled == ["Agent draft"]
    assert records[0]["ai_reply"] == "Agent draft"
    assert records[0]["sent"] is False


def test_manual_mode_does_not_fill_agent_draft_when_validation_fails(monkeypatch):
    cfg = _browser_cfg("manual")
    monkeypatch.setattr(store_navigator, "_run_agent", lambda *args: _agent_result(), raising=False)
    monkeypatch.setattr(store_navigator.sender_mod, "validate_reply", lambda *args: (False, "bad reply"))
    monkeypatch.setattr(
        store_navigator.sender_mod,
        "should_auto_send",
        lambda *args: (_ for _ in ()).throw(AssertionError("manual Agent must not use should_auto_send")),
    )

    summary, reader, records = _run_browser(monkeypatch, cfg)

    assert summary["sent"] == 0
    assert reader.filled == []
    assert records[0]["sent"] is False


def test_agent_error_falls_back_to_rule_draft_only_when_configured(monkeypatch):
    fallback_cfg = _browser_cfg("manual", fallback_to_rules=True)
    no_fallback_cfg = _browser_cfg("manual", fallback_to_rules=False)
    error_result = _agent_result(can_fill_draft=False, error_category="client_error")
    monkeypatch.setattr(store_navigator, "_run_agent", lambda *args: error_result, raising=False)
    monkeypatch.setattr(store_navigator.sender_mod, "validate_reply", lambda *args: (True, ""))
    monkeypatch.setattr(
        store_navigator.sender_mod,
        "should_auto_send",
        lambda *args: (_ for _ in ()).throw(AssertionError("manual Agent must not use should_auto_send")),
    )

    _, fallback_reader, fallback_records = _run_browser(monkeypatch, fallback_cfg)
    _, no_fallback_reader, no_fallback_records = _run_browser(monkeypatch, no_fallback_cfg)

    assert fallback_reader.filled == [fallback_cfg["closing_reply"]]
    assert fallback_records[0]["agent_error_category"] == "client_error"
    assert no_fallback_reader.filled == []
    assert no_fallback_records[0]["agent_error_category"] == "client_error"


def test_risk_message_bypasses_agent_and_keeps_empty_agent_audit(monkeypatch):
    cfg = _browser_cfg("manual")
    cfg["risk_keywords"] = ["RISK"]
    monkeypatch.setattr(
        store_navigator,
        "_run_agent",
        lambda *args: (_ for _ in ()).throw(AssertionError("risk message must bypass Agent")),
        raising=False,
    )

    _, reader, records = _run_browser(monkeypatch, cfg, FakeReader("RISK"))

    assert reader.filled == []
    assert records[0]["risk"] is True
    assert records[0]["agent_error_category"] is None
    assert records[0]["agent_tools"] == ""


def test_disabled_agent_keeps_existing_rule_draft_path(monkeypatch):
    cfg = copy.deepcopy(CFG)
    cfg["send"]["auto_send"] = False
    cfg["agent"]["enabled"] = False
    monkeypatch.setattr(
        store_navigator,
        "_run_agent",
        lambda *args: (_ for _ in ()).throw(AssertionError("disabled Agent must not run")),
        raising=False,
    )

    _, reader, records = _run_browser(monkeypatch, cfg)

    assert reader.filled == [cfg["closing_reply"]]
    assert records[0]["agent_action"] is None


def test_api_process_never_calls_agent_and_keeps_empty_agent_audit(monkeypatch):
    cfg = _browser_cfg("shadow")
    monkeypatch.setattr(
        store_navigator,
        "_run_agent",
        lambda *args: (_ for _ in ()).throw(AssertionError("API flow must not run Agent")),
        raising=False,
    )
    records = []

    summary = store_navigator.process_all_api(FakeApi(), cfg, records.append)

    assert summary["sent"] == 0
    assert records[0]["agent_action"] is None
    assert records[0]["agent_tools"] == ""
