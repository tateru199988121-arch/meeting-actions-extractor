"""LLM 介面層。SDK 延遲載入，保留 token 用量與可重試性，重試由 extract 控制。"""
import hashlib
import json
import threading
from typing import Dict, List, Mapping, Optional, Tuple

from actions.config import AppConfig, ConfigError
from actions.logging_utils import get_logger

_LOGGER = get_logger("actions.llm")

# 單價（每百萬 tokens USD：input, output）。查價日期 2026-12-24，
# 來源：Anthropic／OpenAI 官方定價頁；Anthropic 價格為 prompt ≤ 100K 的標準價。
# 比對採「最長前綴優先」，因此更具體的型號（如 claude-opus-4-5、gpt-4.1-nano）
# 不會被較短的前綴（claude-opus-4、gpt-4.1）吃掉。未知模型可透過環境變數覆蓋。
MODEL_PRICING_PER_1M: Dict[str, Tuple[float, float]] = {
    "claude-3-5-haiku": (0.80, 4.00),
    "claude-haiku-4-5": (1.00, 5.00),
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-3-5-sonnet": (3.00, 15.00),
    "claude-sonnet-4": (3.00, 15.00),
    "claude-sonnet-5-6": (2.00, 10.00),
    "claude-opus-4": (15.00, 75.00),
    "claude-opus-4-5": (5.00, 25.00),
    "claude-opus-4-6": (5.00, 25.00),
    "claude-opus-4-7": (5.00, 25.00),
    "claude-opus-4-8": (5.00, 25.00),
    "claude-opus-5-6": (4.00, 20.00),
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4o": (2.50, 10.00),
    "gpt-4.1-nano": (0.10, 0.40),
    "gpt-4.1-mini": (0.40, 1.60),
    "gpt-4.1": (2.00, 8.00),
}

_NON_RETRYABLE_STATUS_CODES = frozenset({400, 401, 403, 404, 422})


class LLMError(Exception):
    """LLM 呼叫失敗（逾時、429、認證失敗、mock 用完等）。"""

    def __init__(
        self,
        message: str,
        *,
        retryable: bool = True,
        status_code: Optional[int] = None,
    ) -> None:
        super().__init__(message)
        self.retryable = retryable
        self.status_code = status_code


class LLMResponse(str):
    """相容 str 的 LLM 回應結構體，同時攜帶 text、token 用量與 model 資訊。"""

    text: str
    input_tokens: Optional[int]
    output_tokens: Optional[int]
    model: Optional[str]

    def __new__(
        cls,
        text: str,
        *,
        input_tokens: Optional[int] = None,
        output_tokens: Optional[int] = None,
        model: Optional[str] = None,
    ) -> "LLMResponse":
        instance = super().__new__(cls, text)
        instance.text = text
        instance.input_tokens = input_tokens
        instance.output_tokens = output_tokens
        instance.model = model
        return instance


def estimate_cost_usd(
    model: Optional[str],
    input_tokens: Optional[int],
    output_tokens: Optional[int],
    *,
    input_rate_per_1m: Optional[float] = None,
    output_rate_per_1m: Optional[float] = None,
) -> Optional[float]:
    """依模型單價與 token 用量估算呼叫成本（USD）；無法判定單價時回傳 None。"""
    if model == "mock":
        return 0.0
    if input_tokens is None or output_tokens is None:
        return None
    if input_rate_per_1m is not None and output_rate_per_1m is not None:
        in_rate, out_rate = input_rate_per_1m, output_rate_per_1m
    else:
        if not model:
            return None
        normalized = model.lower().split("/")[-1]
        matched = next(
            (
                MODEL_PRICING_PER_1M[prefix]
                for prefix in sorted(MODEL_PRICING_PER_1M, key=len, reverse=True)
                if normalized.startswith(prefix)
            ),
            None,
        )
        if matched is None:
            return None
        in_rate, out_rate = matched
    return round((input_tokens * in_rate + output_tokens * out_rate) / 1_000_000, 8)


def _extract_status_code(exc: Exception) -> Optional[int]:
    status = getattr(exc, "status_code", None)
    if isinstance(status, int):
        return status
    response = getattr(exc, "response", None)
    resp_status = getattr(response, "status_code", None)
    if isinstance(resp_status, int):
        return resp_status
    return None


def _is_retryable_exception(exc: Exception, status_code: Optional[int]) -> bool:
    if status_code in _NON_RETRYABLE_STATUS_CODES:
        return False
    name = type(exc).__name__
    if name in (
        "AuthenticationError",
        "PermissionDeniedError",
        "BadRequestError",
        "NotFoundError",
        "UnprocessableEntityError",
    ):
        return False
    return True


def _as_int_or_none(value: object) -> Optional[int]:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    return None


class MockLLM:
    """每筆會議各自依序消耗 mock 回應，錯誤延後至呼叫時回報。"""

    def __init__(self, path: str, *, retry_backoff_base: float = 0.0) -> None:
        self.model = "mock"
        self.retry_backoff_base = retry_backoff_base
        self.input_cost_per_1m: Optional[float] = 0.0
        self.output_cost_per_1m: Optional[float] = 0.0
        self.cache_identity = "mock:unreadable"
        try:
            with open(path, "rb") as source:
                self.cache_identity = "mock:" + hashlib.sha256(source.read()).hexdigest()
        except OSError:
            pass
        self._lock = threading.Lock()
        self._responses: Dict[str, List[str]] = {}
        self._counts: Dict[str, int] = {}
        self._errors: Dict[str, str] = {}
        self._file_error: Optional[str] = None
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
        _LOGGER.warning(message, extra={"event": "mock_warning"})

    def complete(self, meeting_id: str, system: str, user: str) -> LLMResponse:
        with self._lock:
            if self._file_error:
                raise LLMError(self._file_error, retryable=True)
            if meeting_id in self._errors:
                raise LLMError(self._errors[meeting_id], retryable=True)
            attempt = self._counts.get(meeting_id, 0)
            self._counts[meeting_id] = attempt + 1
            responses = self._responses.get(meeting_id, [])
            if attempt >= len(responses):
                raise LLMError(
                    "no mock response for {} at attempt {}".format(meeting_id, attempt + 1),
                    retryable=True,
                )
            return LLMResponse(responses[attempt], input_tokens=0, output_tokens=0, model="mock")


class AnthropicLLM:
    """Anthropic Messages API adapter."""

    def __init__(
        self,
        api_key: str,
        model: str,
        base_url: Optional[str] = None,
        timeout: float = 30.0,
        max_tokens: int = 2000,
        retry_backoff_base: float = 0.5,
        input_cost_per_1m: Optional[float] = None,
        output_cost_per_1m: Optional[float] = None,
    ) -> None:
        self.cache_identity = "anthropic:{}:{}".format(model, base_url or "")
        self.model = model
        self.timeout = timeout
        self.max_tokens = max_tokens
        self.retry_backoff_base = retry_backoff_base
        self.input_cost_per_1m = input_cost_per_1m
        self.output_cost_per_1m = output_cost_per_1m
        try:
            from anthropic import Anthropic

            if base_url is not None:
                self.client = Anthropic(
                    api_key=api_key, timeout=timeout, max_retries=0, base_url=base_url
                )
            else:
                self.client = Anthropic(api_key=api_key, timeout=timeout, max_retries=0)
        except Exception as exc:
            raise LLMError(str(exc), retryable=False) from exc

    def complete(self, meeting_id: str, system: str, user: str) -> LLMResponse:
        try:
            response = self.client.messages.create(
                model=self.model,
                system=system,
                messages=[{"role": "user", "content": user}],
                temperature=0,
                max_tokens=self.max_tokens,
            )
            text = "".join(block.text for block in response.content if block.type == "text")
            usage = getattr(response, "usage", None)
            input_tokens = _as_int_or_none(getattr(usage, "input_tokens", None))
            output_tokens = _as_int_or_none(getattr(usage, "output_tokens", None))
            response_model = getattr(response, "model", None) or self.model
            return LLMResponse(
                text,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                model=str(response_model),
            )
        except LLMError:
            raise
        except Exception as exc:
            status_code = _extract_status_code(exc)
            raise LLMError(
                str(exc),
                retryable=_is_retryable_exception(exc, status_code),
                status_code=status_code,
            ) from exc


class OpenAILLM:
    """OpenAI Chat Completions API adapter."""

    def __init__(
        self,
        api_key: str,
        model: str,
        base_url: Optional[str] = None,
        timeout: float = 30.0,
        max_tokens: int = 2000,
        retry_backoff_base: float = 0.5,
        input_cost_per_1m: Optional[float] = None,
        output_cost_per_1m: Optional[float] = None,
    ) -> None:
        self.cache_identity = "openai:{}:{}".format(model, base_url or "")
        self.model = model
        self.timeout = timeout
        self.max_tokens = max_tokens
        self.retry_backoff_base = retry_backoff_base
        self.input_cost_per_1m = input_cost_per_1m
        self.output_cost_per_1m = output_cost_per_1m
        try:
            from openai import OpenAI

            if base_url is not None:
                self.client = OpenAI(
                    api_key=api_key, timeout=timeout, max_retries=0, base_url=base_url
                )
            else:
                self.client = OpenAI(api_key=api_key, timeout=timeout, max_retries=0)
        except Exception as exc:
            raise LLMError(str(exc), retryable=False) from exc

    def complete(self, meeting_id: str, system: str, user: str) -> LLMResponse:
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                temperature=0,
                max_tokens=self.max_tokens,
            )
            content = response.choices[0].message.content
            if not isinstance(content, str):
                raise LLMError("LLM response has no text content", retryable=True)
            usage = getattr(response, "usage", None)
            input_tokens = _as_int_or_none(getattr(usage, "prompt_tokens", None))
            output_tokens = _as_int_or_none(getattr(usage, "completion_tokens", None))
            response_model = getattr(response, "model", None) or self.model
            return LLMResponse(
                content,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                model=str(response_model),
            )
        except LLMError:
            raise
        except Exception as exc:
            status_code = _extract_status_code(exc)
            raise LLMError(
                str(exc),
                retryable=_is_retryable_exception(exc, status_code),
                status_code=status_code,
            ) from exc


def build_client(env: Mapping[str, str]):
    """依環境變數建立 client；mock 模式不需要 SDK 或 API 設定。"""
    config = AppConfig.from_env(env)
    if config.llm_mode == "mock":
        backoff = 0.0 if config.retry_backoff_base is None else config.retry_backoff_base
        return MockLLM(config.mock_file, retry_backoff_base=backoff)
    if not config.llm_api_key or not config.llm_model:
        raise ConfigError("set LLM_API_KEY and LLM_MODEL, or use ACTIONS_LLM=mock")
    clients = {"anthropic": AnthropicLLM, "openai": OpenAILLM}
    if config.llm_provider not in clients:
        raise ConfigError("unsupported LLM_PROVIDER: {}".format(config.llm_provider))
    backoff = 0.5 if config.retry_backoff_base is None else config.retry_backoff_base
    return clients[config.llm_provider](
        config.llm_api_key,
        config.llm_model,
        base_url=config.llm_base_url,
        timeout=config.llm_timeout,
        max_tokens=config.llm_max_tokens,
        retry_backoff_base=backoff,
        input_cost_per_1m=config.input_cost_per_1m,
        output_cost_per_1m=config.output_cost_per_1m,
    )


__all__ = [
    "AnthropicLLM",
    "ConfigError",
    "LLMError",
    "LLMResponse",
    "MODEL_PRICING_PER_1M",
    "MockLLM",
    "OpenAILLM",
    "build_client",
    "estimate_cost_usd",
]
