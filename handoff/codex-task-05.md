# Codex 任務單 05：加分項 B2 快取、B3 並行、B4 呼叫紀錄

## 目標需求（照抄題目）

| 編號 | 內容 | 通過條件 |
|---|---|---|
| B2 | 結果快取 | 同一筆紀錄內容完全相同時，第二次 `extract` 不呼叫 LLM。stdout 多一個欄位 `llm_calls`，第二次執行為 0。`--no-cache` 可停用快取 |
| B3 | 並行處理 | `extract --workers N`（1 ≤ N ≤ 8）。輸出檔順序必須和 N=1 時完全相同。N 超出範圍時結束碼 2 |
| B4 | 呼叫紀錄 | `extract --log <usage.jsonl>`，每次 LLM 呼叫寫一行，包含 `meeting_id`、`attempt`、`latency_ms`、`ok`。mock 模式也要寫 |

## 要讓哪些測試變綠

- `tests/test_bonus_extract.py` 全部
- `tests/test_extract.py` 中 stdout 新增 `llm_calls` 的 4 個 CLI 測試
- 其餘全部維持綠：`.venv/bin/python -m pytest -q`（server 測試你的沙箱跑不了，由 Claude 驗）

## 可以改／不准改

- 可以改：`actions/extract.py`、`actions/cli.py`，可新增 `actions/cache.py`。
- 不准改：`tests/`、`mock/`、`meetings.jsonl`、`requirements.txt`、`pytest.ini`；`extract_record(record, client, max_attempts=3)` 既有呼叫方式必須繼續可用（serve 在用）。只用標準函式庫，Python 3.9。

## 設計（照做）

### extract stdout

鍵順序：`processed, ok, failed, skipped_invalid, llm_calls`。`llm_calls` = 本次執行實際呼叫 `client.complete` 的總次數（每次嘗試都算，不論成功失敗）。

### B4：呼叫紀錄

- `extract_record` 新增可選參數 `on_call=None`：每次呼叫 `client.complete` 之後（不論成功失敗、不論回應驗證是否通過），呼叫 `on_call({"meeting_id": ..., "attempt": n, "latency_ms": int(毫秒，四捨五入), "ok": bool, "error": None 或錯誤字串})`。`ok` = 這次呼叫沒有丟 `LLMError` **且** 回應通過 `parse_response` 驗證。latency 用 `time.perf_counter()`，只量 `client.complete` 的時間。
- CLI `--log <path>`：在呼叫任何 LLM 之前就開檔（`"w"`、UTF-8）；開檔失敗 → stderr 一行、回傳 1、不產生輸出檔、stdout 為空。每次 on_call 寫一行 JSON（`ensure_ascii=False`、`allow_nan=False`）並 flush；多執行緒時用 `threading.Lock` 保護寫入。快取命中不寫紀錄（沒有呼叫 LLM）。
- 同一個 on_call 也用來累加 `llm_calls`（用鎖）。

### B2：結果快取

- 新增 `actions/cache.py`：`ResultCache(directory)`，`get(key) -> Optional[dict]`、`put(key, row)`。每個 key 一個檔 `<dir>/<key>.json`。寫入用暫存檔 + `os.replace`。讀寫的任何 `OSError`／JSON 錯誤都只在 stderr 記一行警告，**當作未命中／不寫**，不可讓 extract 失敗。
- 目錄：環境變數 `ACTIONS_CACHE_DIR`，沒設就用目前工作目錄下的 `.actions-cache`。需要時才 `os.makedirs(..., exist_ok=True)`。
- key = `sha256` 十六進位，內容是下列 JSON（`sort_keys=True, ensure_ascii=False, separators=(",", ":")`）：
  - `"record"`：整筆輸入紀錄 dict（所有欄位，內容完全相同才命中）
  - `"prompt"`：`build_prompt(record)` 的 system 字串（prompt 變了就失效）
  - `"llm"`：client 的身分字串。為各 client 加一個屬性 `cache_identity`：真實版為 `"<provider>:<model>:<base_url 或空>"`；`MockLLM` 為 `"mock:" + mock 檔內容的 sha256`（讀不到檔就用 `"mock:unreadable"`）。沒有這個屬性就用類別名稱。若改 `actions/llm.py` 只能新增屬性，不改既有行為。
- 只快取 `status == "ok"` 的列；failed 不寫入快取（下次會重試）。
- `--no-cache`：不讀也不寫快取。

### B3：並行

- `--workers N`：`type=int`，預設 1；不在 1–8 → stderr 一行、回傳 2，**在讀 `.env`、建 client、開 log、寫輸出檔之前就檢查**（`parser.error` 也可以，它回傳 2；但 stdout 必須為空）。非整數由 argparse 回 2。
- 用 `concurrent.futures.ThreadPoolExecutor(max_workers=N)` 的 `map` 處理有效紀錄，結果依輸入順序收集（輸出檔必須與 N=1 時逐位元組相同）。快取查詢也在 worker 內做。
- 建議在 `actions/extract.py` 新增 `run_extract(records, client, workers=1, cache=None, on_call=None) -> (rows, llm_calls)`，CLI 只做接線。

## 完成條件

```bash
.venv/bin/python -m pytest -q
```

除了沙箱無法綁 port 的 server 測試，全部綠。用 `.venv/bin/python`。不准依特定 id 或內文寫死。

不要 commit，完成後回報改了哪些檔案與測試輸出。
