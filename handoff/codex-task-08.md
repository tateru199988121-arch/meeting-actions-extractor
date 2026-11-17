# Codex 任務單 08：第二次驗收的三個問題

題目相關規定：期限「同一句有兩個日期」（第六節第 5 類）；「輸入檔：不得被修改」；serve 所有回應都要是 JSON。

## 要讓哪些測試變綠

- `tests/test_extract.py`：`test_two_dates_llm_due_kept_when_among_candidates`、`test_two_dates_wrong_llm_due_uses_nearest_to_task`、`test_cli_refuses_to_overwrite_input`
- `tests/test_server.py::test_short_body_times_out_with_json`（你的沙箱不能綁 port，由 Claude 驗）
- 其餘全部維持綠：`.venv/bin/python -m pytest -q`

## 可以改／不准改

可以改：`actions/deadline.py`、`actions/extract.py`、`actions/cli.py`、`actions/server.py`。不准改 `tests/` 與其他檔案。對外簽名不變（`resolve_due` 行為不變）。只用標準函式庫，Python 3.9。

## 修法（照做）

### 1. 同一句兩個期限（`deadline.py` + `extract.py`）

- `deadline.py` 新增 `find_dues(text, meeting_date) -> List[Tuple[int, int, Optional[str], Optional[str]]]`：回傳 text 中**所有**期限說法 `(start, end, due, warning)`，依出現位置排序，判斷與換算規則和 `resolve_due` 完全相同（`resolve_due` 可改成取 `find_dues` 的第一個，或維持原樣，但兩者結果必須一致）。用 `_DEADLINE.finditer`。
- `extract.py` `_postprocess` 決定 due 的順序改成：
  1. 有句子且 `due_text` 非空並出現在句子中 → `resolve_due(due_text)`，若 due 或 warning 非 None 就採用（同現在）。
  2. 否則 `cands = find_dues(句子)`：
     - 0 個 → `(None, None)`
     - 1 個 → 用它
     - 多個：若 LLM 的 `due` 非 None 且等於某個候選的 due → 用那個候選；否則若 `task`（strip 後）出現在句子裡，取與 task 起點距離最近的候選（距離 = 候選區間與 task 區間之間的字元距離，重疊為 0；同距離取較前者）；否則取第一個。
  3. 沒有句子 → 維持現狀（LLM 的 due）。

### 2. 不可覆寫輸入檔（`cli.py`）

`extract`：在讀 `.env`、建 client、開 log 之前，若 `os.path.realpath(args.out)` 或 `os.path.realpath(args.log)`（有給時）等於 `os.path.realpath(args.input)`，stderr 一行 `error: --out/--log must not be the input file`，回傳 2，什麼都不寫。`--out` 與 `--log` 指向同一檔也同樣回 2。

### 3. body 不足逾時（`server.py`）

- `_Handler` 類別屬性 `timeout = 5`（BaseHTTPRequestHandler 會套到 socket）。
- 讀 body 時（`self.rfile.read(length)`）若發生 `socket.timeout`（Python 3.9 是 `socket.timeout`，也攔 `TimeoutError`）或讀到的長度小於 Content-Length → 回 408 `{"error": "REQUEST_TIMEOUT"}`，`close_connection = True`。
- 注意：閒置的 keep-alive 連線逾時時 BaseHTTPRequestHandler 會自己關閉，不需回應；不要因此印 Traceback。

## 完成條件

```bash
.venv/bin/python -m pytest -q
```

除沙箱無法綁 port 的 server 測試外全綠。用 `.venv/bin/python`。不准依特定 id 或內文寫死。

不要 commit，完成後回報改了哪些檔案與測試輸出。
