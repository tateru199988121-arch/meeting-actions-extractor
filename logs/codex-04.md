已完成修正，僅修改指定的 7 個檔案：

- `actions/extract.py`：句子定位、空白 owner、含說明文字的 JSON 解析。
- `actions/io_utils.py`、`validate.py`、`report.py`：嚴格拒絕 NaN、Infinity 與溢位數值。
- `actions/deadline.py`：修正 M/D 誤判。
- `actions/server.py`：任意 HTTP 方法分派、JSON 錯誤回應。
- `actions/cli.py`：移除重複金鑰提示、嚴格 JSON 輸出。

測試結果：

- 排除 server：`199 passed, 1 deselected`
- 完整測試：`2 failed, 202 passed, 1 deselected, 33 errors`；所有失敗與錯誤皆因綁定 port 遭 `PermissionError`，待 Claude 外部驗證。
- 14 項記憶體 HTTP 檢查全部通過；Python 3.9 語法與 `git diff --check` 通過。

未修改禁止項目，未 commit。