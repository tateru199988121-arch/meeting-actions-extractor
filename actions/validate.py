"""功能 1：欄位驗證（介面樁，待實作）。"""
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class ValidationResult:
    summary: Dict[str, Any]                      # {"total", "valid", "invalid"}，即 stdout JSON
    valid_records: List[Dict[str, Any]] = field(default_factory=list)  # 依輸入順序


def validate_record(obj: Any) -> List[str]:
    """回傳單筆錯誤代碼（不含 DUPLICATE_ID），依題目表格順序。"""
    raise NotImplementedError


def validate_lines(lines: List[Optional[str]]) -> ValidationResult:
    """lines[i] 是第 i+1 行文字；None 表示該行無法以 UTF-8 解碼。"""
    raise NotImplementedError
