"""LLM 介面層（介面樁）。所有外部錯誤都轉成 LLMError。"""


class LLMError(Exception):
    """LLM 呼叫失敗（逾時、429、mock 用完等）。"""


class ConfigError(Exception):
    """非 mock 模式且 LLM_API_KEY 或 LLM_MODEL 未設定。"""


class MockLLM:
    """ACTIONS_LLM=mock：依 ACTIONS_MOCK_FILE 依序回傳字串（介面樁）。"""

    def __init__(self, path: str):
        raise NotImplementedError

    def complete(self, meeting_id: str, system: str, user: str) -> str:
        raise NotImplementedError


def build_client(env):
    """依環境變數建立 LLM client；非 mock 且缺 Key/Model 時丟 ConfigError（介面樁）。"""
    raise NotImplementedError
