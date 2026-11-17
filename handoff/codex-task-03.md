# Codex 任務單 03：功能 3 `report` 與功能 4 `serve`

## 目標需求（照抄題目）

### 功能 3：`CMD report <result.jsonl> --today YYYY-MM-DD`

讀功能 2 的輸出檔，依負責人統計待辦。stdout：

```json
{"today": "2026-11-16", "excluded_meetings": 1, "owners": [{"owner": "李佳穎", "total": 2, "overdue": 1, "due_within_7_days": 1, "no_due": 0}]}
```

- `overdue` 是 `due` 早於 today 的件數；`due_within_7_days` 是 today ≤ `due` ≤ today+7 的件數；`no_due` 是 `due` 為 `null` 的件數。
- `status` 為 `failed` 的紀錄不統計，只計入 `excluded_meetings`。
- `owner` 為 `null` 的待辦歸到 `"(未指派)"`，這一列固定放最後。
- 排序：依 `overdue` 遞減，相同時依 `total` 遞減，再相同時依 `owner` 的 Unicode 碼位遞增。
- 結束碼：0 成功；1 檔案讀不到；2 `--today` 格式錯誤，或任一行不是合法 JSON（stderr 要指出行號）。

### 功能 4：`CMD serve --port <N>`

| 端點 | 情況 | 回應 |
|---|---|---|
| `GET /health` | — | 200 `{"status": "ok"}` |
| `POST /extract` | body 是單筆會議紀錄 JSON，且有效 | 200，內容與功能 2 單行輸出相同 |
| `POST /extract` | body 不是 JSON | 400 `{"errors": ["INVALID_JSON"]}` |
| `POST /extract` | 欄位驗證失敗 | 422 `{"errors": [...]}`，代碼與排序同功能 1，但不檢查 `DUPLICATE_ID` |
| `POST /extract` | LLM 3 次都失敗 | 502 `{"error": "LLM_FAILED"}` |
| 其他路徑 | — | 404 `{"error": "NOT_FOUND"}` |

所有回應的 `Content-Type` 都必須是 `application/json; charset=utf-8`。

## 要讓哪些測試變綠

- `tests/test_report.py`、`tests/test_server.py` 全部
- 其他測試（validate、deadline、extract）保持全綠：最後跑 `.venv/bin/python -m pytest -q`

## 可以改／不准改

- 可以改：`actions/report.py`、`actions/server.py`、`actions/cli.py`。
- 不准改：`tests/`、`mock/`、`meetings.jsonl`、`requirements.txt`、`pytest.ini`，以及 validate／deadline／extract／llm 的對外介面（內部 bug 可修，但要在回報裡說明）。
- 只用標準函式庫。**必須相容 Python 3.9**。

## 介面與設計決定（照做）

### `actions/report.py`

- `build_report(rows, today: date) -> dict`：`rows` 已經是解析好的 dict 清單（結構已驗證）。
  - `status == "failed"` → `excluded_meetings += 1`，不看 items。其他 status 一律統計 items。
  - 每個 item：owner 為 None → `"(未指派)"`。due 為 None → `no_due`；否則轉 date，`< today` → overdue；`today <= due <= today + 7 天` → due_within_7_days；更晚的兩者都不算（但 total 要算）。
  - 每列鍵順序：`owner, total, overdue, due_within_7_days, no_due`。輸出鍵順序：`today, excluded_meetings, owners`。
  - 排序 key：`(-overdue, -total, owner)`（Python 字串比較即碼位）；`"(未指派)"` 不參與排序，固定最後一列。沒有任何待辦時 `owners` 為 `[]`。
- 另寫 `parse_result_lines(lines) -> rows`（給 CLI 用）：用 `io_utils.read_lines`（None 行 = 解碼失敗 = 不合法 JSON）；空白行跳過。每行必須：`json.loads` 成功（攔 `ValueError`、`RecursionError`）、是 dict、有 `status`（str）、有 `items`（list），每個 item 是 dict，`owner` 是 str 或 None，`due` 是 None 或 fullmatch `[0-9]{4}-[0-9]{2}-[0-9]{2}` 且日期存在。`status == "failed"` 的行不檢查 items 內容。不符合 → 丟 `ReportInputError(line_no, reason)`。
- CLI `report <input> --today <date>` 順序：
  1. `--today` 必須 fullmatch `[0-9]{4}-[0-9]{2}-[0-9]{2}` 且是真實日期，否則 stderr `error: --today must be YYYY-MM-DD: <值>`，回傳 2（**在讀檔之前檢查**）。
  2. 讀檔 OSError → stderr 一行、回傳 1。
  3. `ReportInputError` → stderr `error: line <N>: <reason>`，回傳 2，stdout 為空。
  4. 成功 → `print_json(report)`，回傳 0。

### `actions/server.py`

- `create_server(host, port, client) -> ThreadingHTTPServer`（`daemon_threads = True`），handler 繼承 `BaseHTTPRequestHandler`，透過 server 物件取得 `client`。
- `log_message` 覆寫成寫 stderr（預設就是 stderr，但確認不寫 stdout）。
- 路由（path 先去掉 `?` 之後的 query string）：
  - `/health`：GET → 200 `{"status": "ok"}`；其他方法 → 405 `{"error": "METHOD_NOT_ALLOWED"}`。
  - `/extract`：POST 才處理；其他方法 → 405 `{"error": "METHOD_NOT_ALLOWED"}`。
  - 其他路徑（任何方法）→ 404 `{"error": "NOT_FOUND"}`。
  - 實作 `do_GET`、`do_POST`、`do_PUT`、`do_DELETE`、`do_PATCH`、`do_HEAD`（HEAD 照 GET 但不送 body 也可以）、`do_OPTIONS`，全部走同一個 dispatch。
- POST /extract：
  - `Content-Length` 缺少 → 視為 0；不是非負整數 → 400 `{"errors": ["INVALID_JSON"]}` 並 `self.close_connection = True`。
  - `Content-Length > 1_048_576` → 413 `{"error": "PAYLOAD_TOO_LARGE"}`；不要讀進全部 body，回應後 `close_connection = True`（為了讓 client 不卡住，可以讀掉並丟棄最多 Content-Length 的資料，分塊讀，每塊 64KB）。
  - 不檢查 request 的 Content-Type。body 以 UTF-8 解碼失敗、`json.loads` 失敗（含 RecursionError）、或結果不是 dict → 400 `{"errors": ["INVALID_JSON"]}`。
  - `validate_record(obj)` 有錯 → 422 `{"errors": errors}`（不檢查 DUPLICATE_ID）。
  - 否則 `extract_record(obj, client)`；`status == "failed"` → 502 `{"error": "LLM_FAILED"}`；否則 200 + 那一行 dict。
  - handler 內任何未預期例外 → 500 `{"error": "INTERNAL_ERROR"}`，錯誤寫 stderr，不可讓連線無回應。
- 所有回應：`Content-Type: application/json; charset=utf-8`、正確的 `Content-Length`、body 為 `json.dumps(..., ensure_ascii=False).encode("utf-8")`。
- CLI `serve --port <N>`：
  - port 用 argparse `type=int`；不在 0–65535 → stderr、回傳 2（`parser.error` 即可）。
  - 載入 `.env`（同 extract，只讀 cwd 的 `.env`）→ `build_client(os.environ)`，`ConfigError` → stderr、回傳 4。
  - 綁 `127.0.0.1`？**不**：綁 `0.0.0.0`（之後要放 Docker）。啟動後 stderr 印一行 `serving on http://0.0.0.0:<port>`，`serve_forever()`；`KeyboardInterrupt` 時正常關閉、回傳 0。綁定失敗（port 被占用）→ stderr、回傳 1。
  - serve 不得寫 stdout。

## 注意：沙箱不能綁 port

你的沙箱禁止綁定連接埠，`tests/test_server.py` 在你那邊可能因 PermissionError 失敗。請照規格實作，自己能跑的部分（report 測試、handler 邏輯）跑綠；server 測試由 Claude 在外面跑。回報時說明哪些是因沙箱無法執行。

## 完成條件

```bash
.venv/bin/python -m pytest -q
```

全綠。一律用 `.venv/bin/python`。不准依特定 id 或內文寫死分支。

不要 commit，完成後回報改了哪些檔案與測試輸出。
