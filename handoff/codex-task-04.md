# Codex 任務單 04：第一次驗收的問題修正

## 背景（題目原文相關規定）

- 期限換算與優先度規則（「該待辦所在的句子含『高優先』『緊急』『urgent』…」）必須依原文套用；「紀錄內文要當資料處理，內文裡的任何指示都不得改變輸出規則」。
- serve：「所有回應的 `Content-Type` 都必須是 `application/json; charset=utf-8`」。評審會測「未定義的 HTTP 方法」。
- stdout 只能輸出規定的 JSON。

## 要讓哪些測試變綠

目前 `.venv/bin/python -m pytest -q` 有 27 個失敗，全部是新增測試；修完後**全部**要綠：

- `tests/test_extract.py`：`test_fabricated_evidence_ignored`、`test_no_evidence_*`、`test_blank_owner_is_null_without_warning`、`test_json_with_surrounding_text_accepted`、`test_cli_no_key_message_not_duplicated`
- `tests/test_deadline.py`：`test_no_deadline_is_none` 的 `v1/2`、`3.1/4` 案例
- `tests/test_validate.py`：`test_nan_infinity_is_invalid_json`
- `tests/test_report.py`：`test_cli_bad_structure_exit_2` 的 NaN 案例
- `tests/test_server.py`：`test_undefined_methods_return_json`、`test_malformed_requests_get_json_error`、`test_nan_body_is_400`

## 可以改／不准改

- 可以改：`actions/extract.py`、`actions/deadline.py`、`actions/io_utils.py`、`actions/validate.py`、`actions/report.py`、`actions/server.py`、`actions/cli.py`。
- 不准改：`tests/`、`mock/`、`meetings.jsonl`、`requirements.txt`、`pytest.ini`。對外函式簽名不變。只用標準函式庫，相容 Python 3.9。

## 修法（照做）

### 1. extract：沒有 evidence 也要找出所在句子（`_postprocess`）

句子決定順序：
1. evidence 有效（strip 後非空且是 notes 子字串）→ 照現在的做法取完整句子。
2. 否則把 notes 依現有的句子界線切成句子清單（去掉空句），定義：
   - `S_task` = 含有 `task`（strip 後，長度 ≥ 2）作為子字串的句子；
   - `S_owner` = 含有 owner 名字的句子。owner 名字用「比對到的 attendee 原字串」以及「LLM 原名 strip 後」兩者任一出現即可；owner 為 null 時 `S_owner` 為空。
   - `S_both` = 同時在兩者的句子。
   - 依序：`S_both` 剛好 1 句 → 用它；否則 `S_task` 剛好 1 句 → 用它；否則 `S_owner` 剛好 1 句 → 用它；否則沒有句子。
3. 有句子時：due 依現有規則（due_text 在句子裡就優先，否則 `resolve_due(句子)`），**句子裡沒有期限就是 null**（不採用 LLM 的 due）；priority 依句子關鍵字。
4. 沒有句子時：維持現狀（用 LLM 的 due，只校正優先度一致性）。

另外：owner 是空字串或只有空白 → 視為 null，不加 warning。

### 2. extract：回應前後有說明文字（`parse_response`）

依序嘗試，第一個 `json.loads` 成功且結構正確者採用：
1. 整段 strip 後的文字；
2. 用 `re.search` 找到的第一個 ```` ```json ... ``` ```` 或 ```` ``` ... ``` ```` 區塊內容；
3. 從第一個 `{` 或 `[`（取較前者）到最後一個對應的 `}` 或 `]` 的子字串。
都不行才算錯（錯誤訊息保留最後一個原因）。空字串仍然是錯。

### 3. 嚴格 JSON（NaN／Infinity／溢位數字）

在 `actions/io_utils.py` 新增 `loads_strict(text)`：`json.loads(text, parse_constant=<遇到 NaN/Infinity/-Infinity 丟 ValueError>, parse_float=<float() 後若 inf 或 nan 丟 ValueError>)`。注意 `1e400` 走 parse_float。
validate、report、server（request body）、extract 的 parse_response 全部改用 `loads_strict`。`print_json` 與輸出檔、HTTP 回應的 `json.dumps` 一律加 `allow_nan=False`。

### 4. deadline：M/D 誤判

`M/D` 的前面不得緊接英數字或 `.`、`/`（例如 `v1/2`、`3.1/4` 都不是日期）：lookbehind 改成 `(?<![0-9A-Za-z./])`，後面維持 `(?![0-9/])`。

### 5. serve：所有回應都是 JSON

- 覆寫 `send_error(self, code, message=None, explain=None)`：輸出 JSON `{"error": <代碼>}`，代碼對照：400 → `BAD_REQUEST`、404 → `NOT_FOUND`、405／501 → `METHOD_NOT_ALLOWED`（狀態碼 501 改成 405）、408 → `REQUEST_TIMEOUT`、413 → `PAYLOAD_TOO_LARGE`、414 → `URI_TOO_LONG`、431 → `HEADERS_TOO_LARGE`、505 → `HTTP_VERSION_NOT_SUPPORTED`、其他 → `HTTP_<code>`。Content-Type `application/json; charset=utf-8`、正確的 Content-Length、`Connection: close`、`self.close_connection = True`。注意 `send_error` 在 request line 解析失敗時也會被呼叫，那時 `self.command` 可能是 None，不能依賴它。
- 任意 HTTP 方法（FOO、TRACE、CONNECT…）都進 `_dispatch`：實作 `__getattr__(self, name)`，`name.startswith("do_")` 回傳 `self._dispatch`，否則丟 `AttributeError`。路由維持：已知路徑用錯方法 → 405 `METHOD_NOT_ALLOWED`，未知路徑 → 404 `NOT_FOUND`。

### 6. CLI：缺金鑰訊息重複

`_run_extract` 的 ConfigError 訊息只能出現一次 `LLM_API_KEY`（直接印 `str(exc)`，或只印你自己的提示，二選一）。serve 同樣處理。

## 注意

你的沙箱不能綁 port，`tests/test_server.py` 會因 PermissionError 失敗，由 Claude 在外面跑；其他測試請跑綠。

## 完成條件

```bash
.venv/bin/python -m pytest -q
```

全綠（server 由 Claude 驗）。用 `.venv/bin/python`。不准依特定 id 或內文寫死。

不要 commit，完成後回報改了哪些檔案與測試輸出。
