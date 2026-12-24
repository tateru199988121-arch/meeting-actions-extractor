"""功能 3：解析擷取結果，依負責人統計待辦事項。"""
import re
from datetime import date
from typing import Any, Dict, Iterable, List, Optional

from actions.io_utils import loads_strict


class ReportInputError(ValueError):
    """結果檔某一行不是合法的報表輸入。"""

    def __init__(self, line_no: int, reason: str):
        self.line_no = line_no
        self.reason = reason
        super().__init__("line {}: {}".format(line_no, reason))


def parse_result_lines(
    lines: Iterable[Optional[str]],
    *,
    require_diff_fields: bool = False,
) -> List[Dict[str, Any]]:
    """接受 read_lines 的結果，保留空白行與解碼失敗行的行號。"""
    rows = []
    for line_no, line in enumerate(lines, start=1):
        if line is not None and not line.strip():
            continue
        if line is None:
            raise ReportInputError(line_no, "invalid JSON: not UTF-8")
        try:
            row = loads_strict(line)
        except (ValueError, RecursionError) as exc:
            raise ReportInputError(line_no, "invalid JSON") from exc
        if not isinstance(row, dict):
            raise ReportInputError(line_no, "record must be an object")
        if require_diff_fields:
            meeting_id = row.get("meeting_id")
            if not isinstance(meeting_id, str) or not meeting_id.strip():
                raise ReportInputError(line_no, "meeting_id must be a non-empty string")
        if not isinstance(row.get("status"), str):
            raise ReportInputError(line_no, "status must be a string")
        if not isinstance(row.get("items"), list):
            raise ReportInputError(line_no, "items must be an array")
        if row["status"] != "failed":
            for index, item in enumerate(row["items"], start=1):
                prefix = "item {}: ".format(index)
                if not isinstance(item, dict):
                    raise ReportInputError(line_no, prefix + "must be an object")
                if "owner" not in item or (item["owner"] is not None and not isinstance(item["owner"], str)):
                    raise ReportInputError(line_no, prefix + "owner must be a string or null")
                if "due" not in item:
                    raise ReportInputError(line_no, prefix + "missing due")
                due = item["due"]
                if due is not None:
                    if not isinstance(due, str) or re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", due) is None:
                        raise ReportInputError(line_no, prefix + "due must be YYYY-MM-DD or null")
                    try:
                        date.fromisoformat(due)
                    except ValueError as exc:
                        raise ReportInputError(line_no, prefix + "due date does not exist") from exc
                if require_diff_fields:
                    task = item.get("task")
                    if not isinstance(task, str) or not task.strip():
                        raise ReportInputError(line_no, prefix + "task must be a non-empty string")
                    priority = item.get("priority")
                    if priority not in ("high", "medium", "low"):
                        raise ReportInputError(line_no, prefix + "priority must be high, medium or low")
        rows.append(row)
    return rows


def build_report(rows: List[Dict[str, Any]], today: date) -> Dict[str, Any]:
    """rows 是 extract 結果檔每一行；回傳 report 的 stdout JSON。"""
    excluded_meetings = 0
    by_owner: Dict[str, Dict[str, Any]] = {}
    for row in rows:
        if row["status"] == "failed":
            excluded_meetings += 1
            continue
        for item in row["items"]:
            owner = "(未指派)" if item["owner"] is None else item["owner"]
            if owner not in by_owner:
                by_owner[owner] = {"owner": owner, "total": 0, "overdue": 0,
                                   "due_within_7_days": 0, "no_due": 0}
            counts = by_owner[owner]
            counts["total"] += 1
            if item["due"] is None:
                counts["no_due"] += 1
            else:
                days = (date.fromisoformat(item["due"]) - today).days
                if days < 0:
                    counts["overdue"] += 1
                elif days <= 7:
                    counts["due_within_7_days"] += 1

    unassigned = by_owner.pop("(未指派)", None)
    owners = sorted(by_owner.values(), key=lambda row: (-row["overdue"], -row["total"], row["owner"]))
    if unassigned is not None:
        owners.append(unassigned)
    return {"today": today.isoformat(), "excluded_meetings": excluded_meetings, "owners": owners}
