"""標準庫 logging 結構化日誌設定，所有日誌僅寫入 stderr，避免污染 stdout JSON。"""
import json
import logging
import sys
from datetime import datetime, timezone
from typing import Any, Dict

_STANDARD_RECORD_ATTRS = frozenset(logging.LogRecord("", 0, "", 0, "", (), None).__dict__.keys())


def _sanitize_text(value: str) -> str:
    return value.replace("\r", " ").replace("\n", " ")


class JsonLogFormatter(logging.Formatter):
    """將 LogRecord 序列化為單行 UTF-8 JSON，防止換行注入。"""

    def format(self, record: logging.LogRecord) -> str:
        payload: Dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": _sanitize_text(record.getMessage()),
        }
        for key, value in record.__dict__.items():
            if key in _STANDARD_RECORD_ATTRS or key.startswith("_") or key in payload:
                continue
            if isinstance(value, str):
                payload[key] = _sanitize_text(value)
            elif isinstance(value, (int, float, bool)) or value is None:
                payload[key] = value
            else:
                payload[key] = _sanitize_text(str(value))
        return json.dumps(payload, ensure_ascii=False, allow_nan=False)


class _StructuredStreamHandler(logging.StreamHandler):
    """標記已由 actions 初始化的 stderr 結構化日誌 handler。"""


def configure_logging(level: str = "INFO") -> logging.Logger:
    """初始化 actions 命名空間的 stderr 結構化日誌器。"""
    logger = logging.getLogger("actions")
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    logger.setLevel(numeric_level)
    logger.propagate = False
    if not any(isinstance(handler, _StructuredStreamHandler) for handler in logger.handlers):
        handler = _StructuredStreamHandler(sys.stderr)
        handler.setFormatter(JsonLogFormatter())
        logger.addHandler(handler)
    return logger


def get_logger(name: str) -> logging.Logger:
    """取得模組日誌器並確保已掛載 stderr 結構化 handler。"""
    configure_logging()
    return logging.getLogger(name)
