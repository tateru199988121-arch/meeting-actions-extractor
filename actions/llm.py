"""LLM 介面層（介面樁）。所有外部錯誤都轉成 LLMError。"""


class LLMError(Exception):
    """LLM 呼叫失敗（逾時、429、mock 用完等）。"""


class ConfigError(Exception):
    """非 mock 模式且 LLM_API_KEY 或 LLM_MODEL 未設定。"""
