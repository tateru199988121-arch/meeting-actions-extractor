已完成，未 commit。

修改檔案：

- [actions/diff.py](/Users/tateru/Desktop/光寶/actions/diff.py)、[actions/cli.py](/Users/tateru/Desktop/光寶/actions/cli.py)：實作 B5 比對、去重排序、錯誤訊息與結束碼。
- [actions/server.py](/Users/tateru/Desktop/光寶/actions/server.py)、新增 [actions/web.py](/Users/tateru/Desktop/光寶/actions/web.py)：實作離線網頁、GET／HEAD、結果表格及錯誤顯示，使用 `textContent` 防止 XSS。
- [actions/cache.py](/Users/tateru/Desktop/光寶/actions/cache.py)：快取不存在時不印警告。

執行 `.venv/bin/python -m pytest -q`：

```text
2 failed, 225 passed, 1 deselected, 36 errors in 5.84s
```

2 個失敗與 36 個錯誤皆因沙箱禁止綁定 port，待 Claude 驗證。另以不開 port 的方式驗證 9 組 HTTP 路由、7 組 JS 情境，以及 diff 邊界與快取行為，全部通過。`git diff --check` 通過。