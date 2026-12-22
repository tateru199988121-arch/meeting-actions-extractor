"""共用的 UTF-8 行讀取及 JSON 輸出。"""
import json
import math
import sys
from typing import Any, List, Optional


def loads_strict(text: str) -> Any:
    """解析標準 JSON，拒絕非有限數值（包含浮點數溢位）。"""
    def reject_constant(value: str) -> Any:
        raise ValueError("invalid JSON constant: " + value)

    def finite_float(value: str) -> float:
        number = float(value)
        if not math.isfinite(number):
            raise ValueError("non-finite JSON number: " + value)
        return number

    return json.loads(text, parse_constant=reject_constant, parse_float=finite_float)


def read_lines(path: str) -> List[Optional[str]]:
    """保留行號，將各行獨立解碼；無法解碼的行以 None 表示。"""
    with open(path, "rb") as source:
        parts = source.read().split(b"\n")
    if parts[-1] == b"":
        parts.pop()

    lines: List[Optional[str]] = []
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
    sys.stdout.buffer.write((json.dumps(obj, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8"))
    sys.stdout.buffer.flush()
