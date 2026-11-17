# Codex 任務單 03-fix：serve 併發連線被 reset

失敗測試：`tests/test_server.py::test_concurrent_requests`（10 個 thread 同時送 20 個 POST /extract）→ `ConnectionResetError: [Errno 54]`。

根因（Claude 已診斷）：`ThreadingHTTPServer` 預設 `request_queue_size = 5`，macOS listen backlog 滿了直接 reset。

修法：在 `actions/server.py` 定義子類別（例如 `class _Server(ThreadingHTTPServer)`），設 `request_queue_size = 128`、`daemon_threads = True`、`allow_reuse_address = True`，`create_server` 改用它。不要改其他行為。

可以改：`actions/server.py`。不准改：`tests/` 與其他檔案。用 `.venv/bin/python`，Python 3.9 相容。
你的沙箱不能綁 port，server 測試由 Claude 在外面跑；你只需確認 `.venv/bin/python -m pytest tests/test_report.py tests/test_validate.py tests/test_extract.py tests/test_deadline.py -q` 仍全綠。

不要 commit，完成後回報改了哪些檔案與測試輸出。
