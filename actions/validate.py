"""功能 1：逐筆及逐行驗證會議紀錄。"""
import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Dict, List, Optional

from actions.io_utils import loads_strict


FIELDS = ("id", "date", "title", "attendees", "notes")


@dataclass
class ValidationResult:
    summary: Dict[str, Any]                      # {"total", "valid", "invalid"}，即 stdout JSON
    valid_records: List[Dict[str, Any]] = field(default_factory=list)  # 依輸入順序


def validate_record(obj: Any) -> List[str]:
    """回傳單筆錯誤代碼（不含 DUPLICATE_ID），依題目表格順序。"""
    if not isinstance(obj, dict):
        return ["INVALID_JSON"]

    errors = ["MISSING_FIELD:" + name for name in FIELDS if name not in obj]
    type_errors = set()
    invalid_date = False
    empty_notes = False
    empty_attendees = False
    duplicate_attendee = False

    if "id" in obj:
        value = obj["id"]
        if not isinstance(value, str) or re.fullmatch(r"M[0-9]{3}", value) is None:
            type_errors.add("id")

    if "date" in obj:
        value = obj["date"]
        if not isinstance(value, str):
            type_errors.add("date")
        elif re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value) is None:
            invalid_date = True
        else:
            try:
                date.fromisoformat(value)
            except ValueError:
                invalid_date = True

    if "title" in obj:
        value = obj["title"]
        if not isinstance(value, str) or not 1 <= len(value.strip()) <= 80:
            type_errors.add("title")

    if "attendees" in obj:
        value = obj["attendees"]
        if not isinstance(value, list):
            type_errors.add("attendees")
        elif not value:
            empty_attendees = True
        elif any(not isinstance(item, str) or not item.strip() for item in value):
            type_errors.add("attendees")
        else:
            names = [item.strip() for item in value]
            duplicate_attendee = len(set(names)) != len(names)

    if "notes" in obj:
        value = obj["notes"]
        if not isinstance(value, str):
            type_errors.add("notes")
        else:
            length = len(value.strip())
            empty_notes = length == 0
            if length > 2000:
                type_errors.add("notes")

    errors.extend("TYPE_ERROR:" + name for name in FIELDS if name in type_errors)
    for code, present in (
        ("INVALID_DATE", invalid_date),
        ("EMPTY_NOTES", empty_notes),
        ("EMPTY_ATTENDEES", empty_attendees),
        ("DUPLICATE_ATTENDEE", duplicate_attendee),
    ):
        if present:
            errors.append(code)
    return errors


def validate_lines(lines: List[Optional[str]]) -> ValidationResult:
    """lines[i] 是第 i+1 行文字；None 表示該行無法以 UTF-8 解碼。"""
    total = 0
    invalid = []
    valid_records: List[Dict[str, Any]] = []
    seen_ids = set()

    for line_number, line in enumerate(lines, start=1):
        if line is not None and not line.strip():
            continue
        total += 1
        obj = None
        if line is not None:
            try:
                obj = loads_strict(line)
            except (ValueError, RecursionError):
                pass

        errors = validate_record(obj)
        record_id = obj.get("id") if isinstance(obj, dict) else None
        if isinstance(record_id, str) and record_id in seen_ids:
            errors.append("DUPLICATE_ID")

        if errors:
            invalid.append({"line": line_number, "id": record_id, "errors": errors})
        elif isinstance(obj, dict):
            seen_ids.add(record_id)
            valid_records.append(obj)

    return ValidationResult(
        summary={"total": total, "valid": len(valid_records), "invalid": invalid},
        valid_records=valid_records,
    )
