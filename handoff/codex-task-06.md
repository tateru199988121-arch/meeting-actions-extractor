# Codex 任務單 06：加分項 B5 diff、B1 網頁介面

## 目標需求（照抄題目）

| 編號 | 內容 | 通過條件 |
|---|---|---|
| B1 | 簡單網頁介面 | `GET /` 回傳 HTML 頁面，可貼上單筆紀錄 JSON 並送出。成功時以表格顯示 owner、task、due、priority 和 warnings；失敗時在頁面上顯示錯誤代碼，不得出現空白頁或伺服器錯誤頁 |
| B5 | 結果比對 | `CMD diff <old.jsonl> <new.jsonl>` 輸出 `{"added": [...], "removed": [...]}`。以 `meeting_id` 加 `owner` 加 `task` 判定是否為同一件。無差異時結束碼 0，有差異時結束碼 5 |

## 要讓哪些測試變綠

- `tests/test_bonus_web_diff.py` 全部
- 其餘維持全綠：`.venv/bin/python -m pytest -q`（綁 port 的測試你的沙箱跑不了，由 Claude 驗）

## 可以改／不准改

- 可以改：`actions/diff.py`、`actions/server.py`、`actions/cli.py`，可新增 `actions/web.py`（放 HTML 字串）。
- 不准改：`tests/`、`mock/`、`meetings.jsonl`、`requirements.txt`、`pytest.ini`。只用標準函式庫，Python 3.9。不准引用任何外部 CDN／網路資源（頁面要能離線使用）。

## 設計（照做）

### B5：`actions/diff.py`

- `diff_results(old_rows, new_rows) -> {"added": [...], "removed": [...]}`：
  - 每列的 items（`status == "failed"` 的列視為沒有 items）展開成 `{"meeting_id", "owner", "task", "due", "priority"}`（鍵順序固定）。
  - key = `(meeting_id, owner, task)`。`added` = 在 new 但 key 不在 old 的件；`removed` = 在 old 但 key 不在 new 的件。key 相同但 due／priority 不同 → 不算差異。
  - 同一檔內 key 重複只取第一次出現。
  - 排序：依 `meeting_id`（字串），同 meeting 內依原檔中的出現順序。
- CLI `diff <old> <new>`：用 `io_utils.read_lines` + `report.parse_result_lines` 讀兩個檔（同樣的結構驗證）。任一檔 OSError → stderr 一行、回傳 1；`ReportInputError` → stderr `error: <檔名> line <N>: <reason>`、回傳 2；成功 `print_json`，有差異回傳 5，否則 0。

### B1：`GET /`

- server 路由：path（去掉 query string）為 `/` 且方法 GET（或 HEAD）→ 200，`Content-Type: text/html; charset=utf-8`，回傳單一 HTML 頁面（inline CSS、inline JS，不連外部資源）；`/` 的其他方法 → 405 JSON。其他路由行為不變（`/index.html` 等仍是 404 JSON）。
- 頁面內容：
  - `<textarea>` 讓使用者貼上單筆紀錄 JSON，預先放一個範例（例如 meetings.jsonl 的 M001 格式）；`<button>` 送出。
  - JS 用 `fetch("/extract", {method: "POST", headers: {"Content-Type": "application/json"}, body: textarea.value})`。
  - 回應一律 `await res.text()` 再 `JSON.parse`，parse 失敗也要在頁面顯示訊息（例如 `HTTP 500：回應不是 JSON`），不可空白。網路錯誤（fetch reject）也要顯示。
  - 成功（200）：表格欄位 `owner`、`task`、`due`、`priority`，owner／due 為 null 時顯示 `—` 或 `(未指派)`；items 為空時表格顯示「沒有待辦事項」。warnings 用清單顯示（空時顯示「無」）。
  - 失敗：顯示 HTTP 狀態碼與錯誤代碼：body 有 `errors` 陣列就逐一列出，有 `error` 字串就顯示它（JS 裡需要讀取 `data.errors` 與 `data.error`）。
  - 用 `textContent` 塞值，不可用 `innerHTML` 拼接使用者資料（防 XSS）。
  - 標題 `actions：會議待辦抽取`，畫面簡潔、手機寬度也能用。

### 附帶修正（B2 快取）

`actions/cache.py` 的 `ResultCache.get`：快取檔不存在（`FileNotFoundError`）是正常的未命中，**不要**印警告；其他錯誤（損壞、權限）才印。可以改 `actions/cache.py`。

## 完成條件

```bash
.venv/bin/python -m pytest -q
```

除沙箱無法綁 port 的測試外全綠。用 `.venv/bin/python`。

不要 commit，完成後回報改了哪些檔案與測試輸出。
