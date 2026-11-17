"""功能 3：依負責人統計（介面樁，待實作）。"""
from datetime import date
from typing import Any, Dict, List


def build_report(rows: List[Dict[str, Any]], today: date) -> Dict[str, Any]:
    """rows 是 extract 結果檔每一行；回傳 report 的 stdout JSON。"""
    raise NotImplementedError
