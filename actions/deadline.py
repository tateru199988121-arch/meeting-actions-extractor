"""功能 2：期限換算（介面樁，待實作）。"""
from datetime import date
from typing import Optional, Tuple


def resolve_due(text: str, meeting_date: date) -> Tuple[Optional[str], Optional[str]]:
    """在 text 中找第一個期限說法並換算。回傳 (due 或 None, warning 或 None)。"""
    raise NotImplementedError
