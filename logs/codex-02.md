已完成 `extract`，未 commit。修改檔案：

- [deadline.py](/Users/tateru/Desktop/光寶/actions/deadline.py)：期限換算。
- [extract.py](/Users/tateru/Desktop/光寶/actions/extract.py)：提示詞、回應驗證、後處理與重試。
- [llm.py](/Users/tateru/Desktop/光寶/actions/llm.py)：Anthropic、OpenAI、執行緒安全 mock。
- [cli.py](/Users/tateru/Desktop/光寶/actions/cli.py)：指令接線、原子寫檔與結束碼。
- [validate.py](/Users/tateru/Desktop/光寶/actions/validate.py)：僅新增攔截 `RecursionError`。

指定測試：

```text
.venv/bin/python -m pytest -q tests/test_validate.py tests/test_deadline.py tests/test_extract.py
162 passed, 1 deselected in 1.00s
```

完整測試 `.venv/bin/python -m pytest -q`：

```text
15 failed, 170 passed, 1 deselected, 25 errors in 2.18s
```

完整測試未全綠的原因是範圍外新增的 `report`、`server` 尚未實作，以及環境禁止綁定連接埠。未修改這些模組或測試。

Python 3.9 語法檢查、SDK 錯誤轉換、mock 並行呼叫及原子寫檔失敗檢查均通過。