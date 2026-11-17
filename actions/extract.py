"""功能 2：單筆抽取（介面樁，待實作）。"""
from typing import Any, Dict


def extract_record(record: Dict[str, Any], client: Any, max_attempts: int = 3) -> Dict[str, Any]:
    """回傳結果檔的一行：meeting_id、status、items、warnings、error。"""
    raise NotImplementedError
