import json
import os
import re
import time

import requests


class AgentClientError(RuntimeError):
    """A sanitized error raised when the structured agent call cannot complete."""


_JSON_FENCE_RE = re.compile(r"\A```json\s*\r?\n(.*?)\r?\n?```\s*\Z", re.DOTALL | re.IGNORECASE)


class AgentClient:
    def __init__(self, deepseek_cfg: dict):
        try:
            self._api_key_env = deepseek_cfg["api_key_env"]
            self._base_url = deepseek_cfg["base_url"]
            self._model = deepseek_cfg["model"]
            self._timeout_s = float(deepseek_cfg.get("timeout_s", 30))
            self._max_retries = max(1, int(deepseek_cfg.get("max_retries", 2)))
            self._retry_delay_s = float(deepseek_cfg.get("retry_delay_s", 1))
        except (AttributeError, KeyError, TypeError, ValueError, UnicodeError):
            raise AgentClientError("Agent configuration error.") from None

        if not all(isinstance(value, str) and value for value in (self._api_key_env, self._base_url, self._model)):
            raise AgentClientError("Agent configuration error.")
        if self._timeout_s <= 0 or self._retry_delay_s < 0:
            raise AgentClientError("Agent configuration error.")

        self._session = requests.Session()

    def complete_json(self, system_prompt: str, payload: dict) -> dict:
        api_key = os.environ.get(self._api_key_env)
        if not api_key:
            raise AgentClientError("Agent configuration error.")

        try:
            serialized_payload = json.dumps(payload, ensure_ascii=False)
            serialized_payload.encode("utf-8")
            system_prompt.encode("utf-8")
        except (AttributeError, TypeError, ValueError, UnicodeError, RecursionError):
            raise AgentClientError("Agent JSON error.") from None

        request_payload = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": serialized_payload},
            ],
        }
        response = self._post_with_retry(api_key, request_payload)
        content = self._response_content(response)
        return self._parse_object(content)

    def _post_with_retry(self, api_key: str, request_payload: dict):
        for attempt in range(self._max_retries):
            try:
                response = self._session.post(
                    self._base_url,
                    headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                    json=request_payload,
                    timeout=self._timeout_s,
                )
                response.raise_for_status()
                return response
            except requests.RequestException:
                if attempt < self._max_retries - 1 and self._retry_delay_s:
                    time.sleep(self._retry_delay_s)
        raise AgentClientError("Agent HTTP error.") from None

    @staticmethod
    def _response_content(response) -> str:
        try:
            content = response.json()["choices"][0]["message"]["content"]
            if not isinstance(content, str) or not content.strip():
                raise TypeError
            content.encode("utf-8")
            return content.strip()
        except (AttributeError, IndexError, KeyError, TypeError, ValueError, UnicodeError, RecursionError):
            raise AgentClientError("Agent response error.") from None

    @staticmethod
    def _parse_object(content: str) -> dict:
        fenced = _JSON_FENCE_RE.fullmatch(content)
        if fenced:
            content = fenced.group(1)
        try:
            parsed = json.loads(content)
        except (TypeError, ValueError, UnicodeError, RecursionError):
            raise AgentClientError("Agent JSON error.") from None
        if not isinstance(parsed, dict):
            raise AgentClientError("Agent JSON object error.")
        return parsed
