已完成，僅修改：

- [actions/cache.py](/Users/tateru/Desktop/光寶/actions/cache.py)：快取所有結果；讀取時驗證是 dict 且包含指定五個鍵，否則視為未命中。
- [actions/extract.py](/Users/tateru/Desktop/光寶/actions/extract.py)：移除只處理 `ok` 的限制，命中的 failed 列原樣回傳，保留 status、error。

使用 `.venv/bin/python`（Python 3.9.6）測試輸出：

```text
指定兩項測試：2 passed in 0.34s
非 server 測試：222 passed, 4 deselected in 4.85s
```

另已驗證缺鍵／非 dict 快取會視為未命中，`git diff --check` 通過。server 測試未執行；未修改 tests、未 commit。