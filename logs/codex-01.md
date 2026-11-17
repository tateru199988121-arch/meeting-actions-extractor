已完成，未 commit。

- [actions/validate.py](/Users/tateru/Desktop/光寶/actions/validate.py)：實作欄位驗證、錯誤排序、行號與重複 ID 判定。
- [actions/io_utils.py](/Users/tateru/Desktop/光寶/actions/io_utils.py)：新增逐行 UTF-8 解碼、BOM 處理與 JSON 輸出。
- [actions/cli.py](/Users/tateru/Desktop/光寶/actions/cli.py)：完成 argparse 子指令、讀檔錯誤處理及結束碼。

測試指令：
```bash
.venv/bin/python -m pytest tests/test_validate.py -q
```

輸出：
```text
..............................................................           [100%]
62 passed in 0.44s
```

Python 3.9 語法檢查與 `git diff --check` 均通過。