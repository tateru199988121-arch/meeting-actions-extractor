"""依會議日期尋找並換算內文中的期限。"""
import calendar
import re
from datetime import date, timedelta
from typing import List, Optional, Tuple


_CHINESE_DAYS = "一二三四五六日天"
_ENGLISH_DAYS = (
    r"monday|mon|tuesday|tues|tue|wednesday|wed|"
    r"thursday|thurs|thur|thu|friday|fri|saturday|sat|sunday|sun"
)
_DEADLINE = re.compile(
    r"(?P<next_zh>下週[一二三四五六日天])"
    r"|(?P<next_en>\bnext\s+(?:" + _ENGLISH_DAYS + r")\b)"
    r"|(?P<this_zh>本週[一二三四五六日天])"
    r"|(?P<before_zh>週[一二三四五六日天]前)"
    r"|(?P<by_en>\bby\s+(?:" + _ENGLISH_DAYS + r")\b)"
    r"|(?P<month_day>([0-9]{1,2})\s*月\s*([0-9]{1,2})\s*日)"
    r"|(?P<slash>(?<![0-9A-Za-z./])([0-9]{1,2})/([0-9]{1,2})(?![0-9/]))"
    r"|(?P<tomorrow>明天)"
    r"|(?P<month_end>月底)",
    re.IGNORECASE,
)
_ENGLISH_INDEX = {name: index for index, name in enumerate(
    ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
)}


def resolve_due(text: str, meeting_date: date) -> Tuple[Optional[str], Optional[str]]:
    """在 text 中找第一個期限說法並換算。回傳 (due 或 None, warning 或 None)。"""
    match = _DEADLINE.search(text)
    if match is None:
        return None, None
    return _resolve_match(match, meeting_date)


def find_dues(text: str, meeting_date: date) -> List[Tuple[int, int, Optional[str], Optional[str]]]:
    """依出現位置回傳所有期限的區間、換算日期與警告。"""
    return [(match.start(), match.end(), *_resolve_match(match, meeting_date))
            for match in _DEADLINE.finditer(text)]


def _resolve_match(match: re.Match, meeting_date: date) -> Tuple[Optional[str], Optional[str]]:
    kind = match.lastgroup
    raw = match.group(0)
    try:
        if kind in ("month_day", "slash"):
            month, day = (int(value) for value in re.findall(r"[0-9]+", raw))
            due = date(meeting_date.year, month, day)
            if due < meeting_date:
                due = date(meeting_date.year + 1, month, day)
        elif kind == "tomorrow":
            due = meeting_date + timedelta(days=1)
        elif kind == "month_end":
            due = meeting_date.replace(
                day=calendar.monthrange(meeting_date.year, meeting_date.month)[1]
            )
        else:
            if kind in ("next_en", "by_en"):
                weekday = _ENGLISH_INDEX[raw.split()[-1].lower()[:3]]
            else:
                day_name = raw[2] if kind in ("next_zh", "this_zh") else raw[1]
                weekday = min(_CHINESE_DAYS.index(day_name), 6)
            monday = meeting_date - timedelta(days=meeting_date.weekday())
            due = monday + timedelta(days=weekday)
            if kind in ("next_zh", "next_en") or due <= meeting_date:
                due += timedelta(days=7)
    except (ValueError, OverflowError):
        return None, "INVALID_DUE:" + raw
    return due.isoformat(), None
