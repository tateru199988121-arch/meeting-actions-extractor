"""LLM 介面層。SDK 延遲載入，重試由 extract 控制。"""
import hashlib
import json
import sys
import threading
from typing import Mapping


class LLMError(Exception):
    """LLM 呼叫失敗（逾時、429、mock 用完等）。"""


class ConfigError(Exception):
    """非 mock 模式且 LLM_API_KEY 或 LLM_MODEL 未設定。"""


class MockLLM:
    """每筆會議各自依序消耗 mock 回應，錯誤延後至呼叫時回報。"""

    def __init__(self, path: str):
        self.cache_identity = "mock:unreadable"
        try:
            with open(path, "rb") as source:
                self.cache_identity = "mock:" + hashlib.sha256(source.read()).hexdigest()
        except OSError:
            pass
        self._lock = threading.Lock()
        self._responses = {}
        self._counts = {}
        self._errors = {}
        self._file_error = None
        try:
            with open(path, encoding="utf-8") as source:
                data = json.load(source)
            if not isinstance(data, dict):
                raise ValueError("mock file must contain a JSON object")
        except (OSError, ValueError, UnicodeError, RecursionError) as exc:
            self._file_error = "cannot load mock file: {}".format(exc)
            self._warn(self._file_error)
            return

        for meeting_id, responses in data.items():
            if not isinstance(responses, list) or any(
                not isinstance(response, str) for response in responses
            ):
                self._errors[meeting_id] = "mock responses for {} must be a string array".format(meeting_id)
            else:
                self._responses[meeting_id] = responses
        if self._errors:
            self._warn("; ".join(self._errors.values()))

    @staticmethod
    def _warn(message: str) -> None:
        print("warning: " + message.replace("\r", " ").replace("\n", " "), file=sys.stderr)

    def complete(self, meeting_id: str, system: str, user: str) -> str:
        with self._lock:
            if self._file_error:
                raise LLMError(self._file_error)
            if meeting_id in self._errors:
                raise LLMError(self._errors[meeting_id])
            attempt = self._counts.get(meeting_id, 0)
            self._counts[meeting_id] = attempt + 1
            responses = self._responses.get(meeting_id, [])
            if attempt >= len(responses):
                raise LLMError("no mock response for {} at attempt {}".format(meeting_id, attempt + 1))
            return responses[attempt]


class AnthropicLLM:
    """Anthropic Messages API adapter."""

    def __init__(self, api_key, model, base_url=None, timeout=30):
        self.cache_identity = "anthropic:{}:{}".format(model, base_url or "")
        self.model = model
        try:
            from anthropic import Anthropic

            options = {"api_key": api_key, "timeout": timeout, "max_retries": 0}
            if base_url is not None:
                options["base_url"] = base_url
            self.client = Anthropic(**options)
        except Exception as exc:
            raise LLMError(str(exc)) from exc

    def complete(self, meeting_id: str, system: str, user: str) -> str:
        try:
            response = self.client.messages.create(
                model=self.model, system=system,
                messages=[{"role": "user", "content": user}],
                temperature=0, max_tokens=2000,
            )
            return "".join(block.text for block in response.content if block.type == "text")
        except Exception as exc:
            raise LLMError(str(exc)) from exc


class OpenAILLM:
    """OpenAI Chat Completions API adapter."""

    def __init__(self, api_key, model, base_url=None, timeout=30):
        self.cache_identity = "openai:{}:{}".format(model, base_url or "")
        self.model = model
        try:
            from openai import OpenAI

            options = {"api_key": api_key, "timeout": timeout, "max_retries": 0}
            if base_url is not None:
                options["base_url"] = base_url
            self.client = OpenAI(**options)
        except Exception as exc:
            raise LLMError(str(exc)) from exc

    def complete(self, meeting_id: str, system: str, user: str) -> str:
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                temperature=0, max_tokens=2000,
            )
            content = response.choices[0].message.content
            if not isinstance(content, str):
                raise LLMError("LLM response has no text content")
            return content
        except Exception as exc:
            raise LLMError(str(exc)) from exc


def build_client(env: Mapping[str, str]):
    """依環境變數建立 client；mock 模式不需要 SDK 或 API 設定。"""
    if env.get("ACTIONS_LLM") == "mock":
        return MockLLM(env.get("ACTIONS_MOCK_FILE", ""))
    api_key = env.get("LLM_API_KEY")
    model = env.get("LLM_MODEL")
    if not api_key or not model:
        raise ConfigError("set LLM_API_KEY and LLM_MODEL, or use ACTIONS_LLM=mock")
    provider = env.get("LLM_PROVIDER", "anthropic")
    clients = {"anthropic": AnthropicLLM, "openai": OpenAILLM}
    if provider not in clients:
        raise ConfigError("unsupported LLM_PROVIDER: {}".format(provider))
    return clients[provider](api_key, model, base_url=env.get("LLM_BASE_URL") or None)
