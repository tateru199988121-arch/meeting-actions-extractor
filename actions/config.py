"""集中化設定管理與延遲 .env 載入。"""
import os
from dataclasses import dataclass
from typing import Mapping, Optional, Tuple


class ConfigError(Exception):
    """設定缺失或不合法（例如缺少 LLM_API_KEY／LLM_MODEL 或數值超界）。"""


def _parse_positive_float(env: Mapping[str, str], key: str, default: float) -> float:
    raw = env.get(key)
    if raw is None or raw == "":
        return default
    try:
        value = float(raw)
    except ValueError as exc:
        raise ConfigError("{} must be a positive number: {!r}".format(key, raw)) from exc
    if value <= 0 or value != value:
        raise ConfigError("{} must be a positive number: {!r}".format(key, raw))
    return value


def _parse_non_negative_float(env: Mapping[str, str], key: str, default: Optional[float]) -> Optional[float]:
    raw = env.get(key)
    if raw is None or raw == "":
        return default
    try:
        value = float(raw)
    except ValueError as exc:
        raise ConfigError("{} must be a non-negative number: {!r}".format(key, raw)) from exc
    if value < 0 or value != value:
        raise ConfigError("{} must be a non-negative number: {!r}".format(key, raw))
    return value


def _parse_positive_int(env: Mapping[str, str], key: str, default: int) -> int:
    raw = env.get(key)
    if raw is None or raw == "":
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ConfigError("{} must be a positive integer: {!r}".format(key, raw)) from exc
    if value <= 0:
        raise ConfigError("{} must be a positive integer: {!r}".format(key, raw))
    return value


def _parse_non_negative_int(env: Mapping[str, str], key: str, default: int) -> int:
    raw = env.get(key)
    if raw is None or raw == "":
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ConfigError("{} must be a non-negative integer: {!r}".format(key, raw)) from exc
    if value < 0:
        raise ConfigError("{} must be a non-negative integer: {!r}".format(key, raw))
    return value


@dataclass(frozen=True)
class AppConfig:
    """應用程式執行期設定（由環境變數集中載入並驗證）。"""

    llm_mode: str = "real"
    mock_file: str = ""
    llm_provider: str = "anthropic"
    llm_api_key: Optional[str] = None
    llm_model: Optional[str] = None
    llm_base_url: Optional[str] = None
    llm_timeout: float = 30.0
    llm_max_tokens: int = 2000
    retry_backoff_base: Optional[float] = None
    cache_dir: str = ".actions-cache"
    cache_ttl_seconds: int = 86400
    api_token: Optional[str] = None
    max_concurrency: int = 8
    rate_limit_per_minute: int = 60
    allowed_origins: Tuple[str, ...] = ()
    log_level: str = "INFO"
    input_cost_per_1m: Optional[float] = None
    output_cost_per_1m: Optional[float] = None

    @classmethod
    def from_env(cls, env: Mapping[str, str], cwd: Optional[str] = None) -> "AppConfig":
        base_dir = cwd or os.getcwd()
        llm_mode = "mock" if env.get("ACTIONS_LLM") == "mock" else "real"
        raw_origins = env.get("ACTIONS_ALLOWED_ORIGINS", "")
        origins = tuple(item.strip() for item in raw_origins.split(",") if item.strip())
        return cls(
            llm_mode=llm_mode,
            mock_file=env.get("ACTIONS_MOCK_FILE", ""),
            llm_provider=env.get("LLM_PROVIDER", "anthropic"),
            llm_api_key=env.get("LLM_API_KEY") or None,
            llm_model=env.get("LLM_MODEL") or None,
            llm_base_url=env.get("LLM_BASE_URL") or None,
            llm_timeout=_parse_positive_float(env, "LLM_TIMEOUT", 30.0),
            llm_max_tokens=_parse_positive_int(env, "LLM_MAX_TOKENS", 2000),
            retry_backoff_base=_parse_non_negative_float(env, "ACTIONS_RETRY_BACKOFF_BASE", None),
            cache_dir=env.get("ACTIONS_CACHE_DIR") or os.path.join(base_dir, ".actions-cache"),
            cache_ttl_seconds=_parse_non_negative_int(env, "ACTIONS_CACHE_TTL", 86400),
            api_token=env.get("ACTIONS_API_TOKEN") or None,
            max_concurrency=_parse_positive_int(env, "ACTIONS_MAX_CONCURRENCY", 8),
            rate_limit_per_minute=_parse_positive_int(env, "ACTIONS_RATE_LIMIT", 60),
            allowed_origins=origins,
            log_level=env.get("ACTIONS_LOG_LEVEL", "INFO"),
            input_cost_per_1m=_parse_non_negative_float(env, "LLM_INPUT_COST_PER_1M", None),
            output_cost_per_1m=_parse_non_negative_float(env, "LLM_OUTPUT_COST_PER_1M", None),
        )


def load_env_file(cwd: Optional[str] = None) -> None:
    """延遲載入目前工作目錄的 .env；未安裝 python-dotenv 時優雅略過。"""
    env_path = os.path.join(cwd or os.getcwd(), ".env")
    if not os.path.isfile(env_path):
        return
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    load_dotenv(env_path, override=False)
