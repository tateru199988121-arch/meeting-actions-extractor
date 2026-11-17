"""加分項 B5：以會議、負責人與任務比對兩個 extract 結果檔。"""
from typing import Any, Dict, List


def diff_results(old_rows: List[Dict[str, Any]], new_rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    """以 meeting_id + owner + task 判定同一件；回傳 {"added": [...], "removed": [...]}。"""
    def index_rows(rows):
        indexed = {}
        for row in rows:
            if row["status"] == "failed":
                continue
            for item in row["items"]:
                key = (row["meeting_id"], item["owner"], item["task"])
                if key not in indexed:
                    indexed[key] = {
                        "meeting_id": row["meeting_id"],
                        "owner": item["owner"],
                        "task": item["task"],
                        "due": item["due"],
                        "priority": item["priority"],
                    }
        return indexed

    old = index_rows(old_rows)
    new = index_rows(new_rows)
    # sorted 是穩定排序，同一 meeting 保留來源檔內第一次出現的順序。
    return {
        "added": sorted((item for key, item in new.items() if key not in old),
                        key=lambda item: str(item["meeting_id"])),
        "removed": sorted((item for key, item in old.items() if key not in new),
                          key=lambda item: str(item["meeting_id"])),
    }
