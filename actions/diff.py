"""加分項 B5：比對兩個 extract 結果檔（介面樁，待實作）。"""
from typing import Any, Dict, List


def diff_results(old_rows: List[Dict[str, Any]], new_rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    """以 meeting_id + owner + task 判定同一件；回傳 {"added": [...], "removed": [...]}。"""
    raise NotImplementedError
