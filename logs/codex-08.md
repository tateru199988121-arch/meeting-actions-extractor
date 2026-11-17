已修改，未動 `tests/`、未 commit：

- [deadline.py](/Users/tateru/Desktop/光寶/actions/deadline.py)、[extract.py](/Users/tateru/Desktop/光寶/actions/extract.py)：新增期限候選與選擇邏輯。
- [cli.py](/Users/tateru/Desktop/光寶/actions/cli.py)：提前拒絕輸入、輸出、log 路徑衝突。
- [server.py](/Users/tateru/Desktop/光寶/actions/server.py)：5 秒逾時；body 不足或逾時回 408 JSON。

完整 `.venv/bin/python -m pytest -q` 輸出：
```text
2 failed, 229 passed, 1 deselected, 37 errors in 6.47s
```
全部 39 個失敗／錯誤均因沙箱禁止綁 port。排除需綁 port 的案例後：
```text
226 passed, 4 deselected in 5.47s
```

指定的 extract 測試均通過；408 JSON 與閒置逾時另以不綁 port 的方式驗證通過。

距離公式與測試有衝突，因此依驗收目標採用 **task 起點到候選區間**的距離。