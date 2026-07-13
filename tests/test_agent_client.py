import json

import pytest
import requests

import core.agent_client as agent_client
from core.agent_client import AgentClient, AgentClientError


class FakeResponse:
    def __init__(self, payload=None, error=None):
        self.payload = payload
        self.error = error

    def raise_for_status(self):
        if self.error:
            raise self.error

    def json(self):
        return self.payload


def configured_client(monkeypatch, response, **overrides):
    cfg = {
        "api_key_env": "DEEPSEEK_API_KEY",
        "base_url": "https://example.test/chat/completions",
        "model": "test-model",
        "timeout_s": 7,
        "max_retries": 1,
        "retry_delay_s": 0,
    }
    cfg.update(overrides)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key")
    client = AgentClient(cfg)
    monkeypatch.setattr(client._session, "post", lambda *args, **kwargs: response)
    return client


def test_complete_json_parses_single_fenced_json_and_sends_structured_messages(monkeypatch):
    captured = {}
    response = FakeResponse({"choices": [{"message": {"content": "```json\n{\"intent\": \"other\"}\n```"}}]})
    client = configured_client(monkeypatch, response)

    def post(url, **kwargs):
        captured["url"] = url
        captured.update(kwargs)
        return response

    monkeypatch.setattr(client._session, "post", post)

    result = client.complete_json("trusted system", {"customer_message": "untrusted hello"})

    assert result == {"intent": "other"}
    assert captured["url"] == "https://example.test/chat/completions"
    assert captured["timeout"] == 7
    assert captured["json"]["model"] == "test-model"
    assert captured["json"]["messages"] == [
        {"role": "system", "content": "trusted system"},
        {"role": "user", "content": json.dumps({"customer_message": "untrusted hello"}, ensure_ascii=False)},
    ]


def test_complete_json_rejects_non_object(monkeypatch):
    client = configured_client(monkeypatch, FakeResponse({"choices": [{"message": {"content": "[]"}}]}))

    with pytest.raises(AgentClientError, match="JSON object"):
        client.complete_json("system", {})


def test_complete_json_rejects_missing_api_key(monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    client = AgentClient({"api_key_env": "DEEPSEEK_API_KEY", "base_url": "https://example.test", "model": "m"})

    with pytest.raises(AgentClientError, match="configuration"):
        client.complete_json("system", {})


def test_complete_json_rejects_bad_response_shape(monkeypatch):
    client = configured_client(monkeypatch, FakeResponse({"choices": []}))

    with pytest.raises(AgentClientError, match="response"):
        client.complete_json("system", {})


def test_complete_json_sanitizes_http_error(monkeypatch):
    client = configured_client(monkeypatch, FakeResponse(error=requests.HTTPError("provider response: secret-response")))

    with pytest.raises(AgentClientError, match="HTTP") as exc_info:
        client.complete_json("trusted system", {"customer_message": "private customer text"})

    error = str(exc_info.value)
    assert "test-key" not in error
    assert "secret-response" not in error
    assert "trusted system" not in error
    assert "private customer text" not in error


def test_complete_json_sanitizes_invalid_json_response(monkeypatch):
    client = configured_client(monkeypatch, FakeResponse({"choices": [{"message": {"content": "secret-response"}}]}))

    with pytest.raises(AgentClientError, match="JSON") as exc_info:
        client.complete_json("system prompt", {"customer_message": "private customer text"})

    error = str(exc_info.value)
    assert "test-key" not in error
    assert "secret-response" not in error
    assert "system prompt" not in error
    assert "private customer text" not in error


def test_complete_json_sanitizes_recursive_payload(monkeypatch):
    client = configured_client(monkeypatch, FakeResponse())

    def recursive_dumps(*args, **kwargs):
        raise RecursionError("payload-recursion")

    monkeypatch.setattr(agent_client.json, "dumps", recursive_dumps)

    with pytest.raises(AgentClientError, match="JSON") as exc_info:
        client.complete_json("system prompt", {"customer_message": "private customer text"})

    error = str(exc_info.value)
    assert "RecursionError" not in error
    assert "payload-recursion" not in error
    assert "private customer text" not in error


def test_complete_json_sanitizes_recursive_response_decode(monkeypatch):
    class RecursiveResponse(FakeResponse):
        def json(self):
            raise RecursionError("secret-response")

    client = configured_client(monkeypatch, RecursiveResponse())

    with pytest.raises(AgentClientError, match="response") as exc_info:
        client.complete_json("system prompt", {"customer_message": "private customer text"})

    error = str(exc_info.value)
    assert "RecursionError" not in error
    assert "secret-response" not in error
    assert "private customer text" not in error


def test_complete_json_sanitizes_recursive_content_json(monkeypatch):
    client = configured_client(monkeypatch, FakeResponse({"choices": [{"message": {"content": "secret-response"}}]}))

    def recursive_loads(*args, **kwargs):
        raise RecursionError("content-recursion")

    monkeypatch.setattr(agent_client.json, "loads", recursive_loads)

    with pytest.raises(AgentClientError, match="JSON") as exc_info:
        client.complete_json("system prompt", {"customer_message": "private customer text"})

    error = str(exc_info.value)
    assert "RecursionError" not in error
    assert "content-recursion" not in error
    assert "secret-response" not in error
    assert "private customer text" not in error
