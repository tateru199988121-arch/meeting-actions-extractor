# Codex 任務單 07：B2 失敗結果也要快取

題目 B2：「同一筆紀錄內容完全相同時，第二次 `extract` 不呼叫 LLM。stdout 多一個欄位 `llm_calls`，第二次執行為 0。`--no-cache` 可停用快取」。

目前只快取 `status == "ok"`，所以 `meetings.jsonl` 第二次跑時 M026（失敗）仍呼叫 3 次。改成**所有結果（ok 與 failed）都快取**，快取命中的 failed 列原樣輸出（status、error 都保留）。

要變綠：`tests/test_bonus_extract.py::test_cache_second_run_no_llm_calls`、`test_usage_log_cache_hit_writes_nothing`；其他維持綠（server 測試你的沙箱跑不了）。

可以改：`actions/cache.py`、`actions/extract.py`（拿掉 `status == "ok"` 的條件；命中時仍要驗證快取內容是 dict 且有 `meeting_id`、`status`、`items`、`warnings`、`error` 五個鍵，否則當未命中）。不准改 `tests/`。用 `.venv/bin/python`，Python 3.9。

不要 commit，完成後回報改了哪些檔案與測試輸出。
