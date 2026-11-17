"""共用的 UTF-8 行讀取及 JSON 輸出。"""
import json
import sys
from typing import Any, List, Optional


def read_lines(path: str) -> List[Optional[str]]:
    """保留行號，將各行獨立解碼；無法解碼的行以 None 表示。"""
    with open(path, "rb") as source:
        parts = source.read().split(b"\n")
    if parts[-1] == b"":
        parts.pop()

    lines = []
    for index, part in enumerate(parts):
        if index == 0 and part.startswith(b"\xef\xbb\xbf"):
            part = part[3:]
        if part.endswith(b"\r"):
            part = part[:-1]
        try:
            lines.append(part.decode("utf-8"))
        except UnicodeDecodeError:
            lines.append(None)
    return lines


def print_json(obj: Any) -> None:
    """以 UTF-8 輸出一行 JSON，不受終端機文字編碼影響。"""
    sys.stdout.buffer.write((json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8"))
    sys.stdout.buffer.flush()
