# Codex 任務單 01：功能 1 `validate`

## 目標需求（照抄題目）

`CMD validate <input.jsonl>`：逐行檢查輸入檔。行號從 1 開始，空白行跳過但仍計入行號。

| 欄位 | 規則 |
|---|---|
| `id` | 字串，完全符合 `^M\d{3}$` |
| `date` | 字串，格式 `YYYY-MM-DD`，且是真實存在的日期 |
| `title` | 字串，去除前後空白後長度 1–80 |
| `attendees` | 陣列，至少 1 個元素；每個元素都是去除空白後非空的字串，且不得重複 |
| `notes` | 字串，去除前後空白後長度 1–2000 |

上表以外的欄位一律忽略，不算錯誤。

錯誤代碼（只能用這些，同一筆所有錯誤都列出，依此順序）：
`INVALID_JSON`（該行不是合法 JSON 物件，出現時只回報這一個）、`MISSING_FIELD:<欄位>`、`TYPE_ERROR:<欄位>`（id 是字串但不符格式也算）、`INVALID_DATE`、`EMPTY_NOTES`、`EMPTY_ATTENDEES`、`DUPLICATE_ATTENDEE`、`DUPLICATE_ID`（與前面某筆「本身有效」的紀錄 id 相同；第一筆保留，之後都無效）。

stdout：`{"total": 28, "valid": 16, "invalid": [{"line": 8, "id": "M003", "errors": ["DUPLICATE_ID"]}]}`
`invalid` 依 line 遞增；讀不到 id（缺欄位或 JSON 無效）填 `null`；id 存在但型別錯時原值照填。
結束碼：0 全部有效；2 至少一筆無效；1 檔案不存在或無法讀取（stdout 為空，stderr 一行錯誤訊息）。

## 要讓哪些測試變綠

`tests/test_validate.py` 全部（validate_record、validate_lines、CLI 子行程測試）。

## 可以改／不准改

- 可以新增或修改：`actions/validate.py`、`actions/cli.py`、`actions/io_utils.py`（新檔）。
- 不准改：`tests/` 底下任何檔案、`actions/llm.py` 的既有類別名稱、`meetings.jsonl`、`requirements.txt`、`pytest.ini`。
- 不准新增第三方依賴；只用標準函式庫。**必須相容 Python 3.9**（不可用 `match`、`X | Y` 型別語法等 3.10+ 功能）。

## 介面與細節決定（照做）

`actions/validate.py`（簽名已在檔案裡，不准改簽名）：

- `validate_record(obj) -> List[str]`：不含 `DUPLICATE_ID`。`obj` 不是 dict（陣列、字串、數字、null、布林）→ `["INVALID_JSON"]`。
  - 先列 `MISSING_FIELD`（依 id、date、title、attendees、notes 順序），再列 `TYPE_ERROR`（同順序），再 `INVALID_DATE`、`EMPTY_NOTES`、`EMPTY_ATTENDEES`、`DUPLICATE_ATTENDEE`。
  - 欄位存在但值為 null／錯型別 → `TYPE_ERROR:<欄位>`（不是 MISSING）。注意 Python `bool` 不是字串也不是 list。
  - `id`：必須是 str 且 `re.fullmatch(r"M[0-9]{3}", id)`（只接受 ASCII 數字，`"M001\n"`、全形、阿拉伯數字都不行），否則 `TYPE_ERROR:id`。
  - `date`：非 str → `TYPE_ERROR:date`；str 但不符 `[0-9]{4}-[0-9]{2}-[0-9]{2}`（fullmatch）或日期不存在 → `INVALID_DATE`。
  - `title`：非 str，或 strip 後長度不在 1–80 → `TYPE_ERROR:title`（題目沒有專屬代碼）。
  - `notes`：非 str → `TYPE_ERROR:notes`；strip 後空 → `EMPTY_NOTES`；strip 後 > 2000 → `TYPE_ERROR:notes`。
  - `attendees`：非 list → `TYPE_ERROR:attendees`；空 list → `EMPTY_ATTENDEES`；任一元素非 str 或 strip 後為空 → `TYPE_ERROR:attendees`（只報一次）；元素 strip 後有重複 → `DUPLICATE_ATTENDEE`（有 TYPE_ERROR 時不必再檢查重複）。
  - 長度以 Python `len()`（碼位）計。
- `validate_lines(lines) -> ValidationResult`：`lines[i]` 是第 i+1 行字串（不含換行），`None` 代表該行無法以 UTF-8 解碼 → `INVALID_JSON`。
  - 空字串或只有空白的行跳過，不計入 `total`；`total` = 非空白行數。
  - 每行 `json.loads`，失敗 → `INVALID_JSON`、id 為 null。
  - `DUPLICATE_ID`：若 id 是 str 且已在「先前零錯誤紀錄的 id 集合」裡，附加在錯誤清單最後。只有零錯誤的紀錄才加入集合並進 `valid_records`。
  - `invalid` 每項 `{"line", "id", "errors"}`；id：obj 是 dict 且有 `id` 鍵就填原值（任何型別），否則 null。
- `actions/io_utils.py`：
  - `read_lines(path) -> List[Optional[str]]`：二進位讀檔，依 `b"\n"` 切開，每段去掉結尾 `\r`，逐段 UTF-8 解碼（失敗為 None）；第一段若有 UTF-8 BOM 要去掉；檔尾換行產生的最後一個空段要丟掉。檔案不存在、是資料夾或無法讀取時丟出 `OSError`（不要攔下）。
  - `print_json(obj)`：`json.dumps(obj, ensure_ascii=False)` 加換行，以 UTF-8 bytes 寫到 `sys.stdout.buffer` 並 flush。
- `actions/cli.py`：`main(argv=None) -> int`，用 argparse 建子指令。這次只需 `validate <input>`；請保留之後再加 `extract`、`report`、`serve` 子指令的結構。CLI 只做接線：讀檔（OSError → stderr 一行 `error: cannot read <path>: <原因>`，回傳 1）、呼叫 `validate_lines`、`print_json(summary)`、回傳 0 或 2。不可印出 Traceback；日誌一律寫 stderr。
- `python -m actions` 已經會呼叫 `cli.main()`。

## 完成條件

```bash
.venv/bin/python -m pytest tests/test_validate.py -q
```

全綠。一律用 `.venv/bin/python` 執行，不要用系統 Python、不要 pip install。實作不准依特定 id 或特定內文寫死分支。

不要 commit，完成後回報改了哪些檔案與測試輸出。
