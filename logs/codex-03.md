已完成，未 commit。本次修改：

- [actions/report.py](/Users/tateru/Desktop/光寶/actions/report.py)：逐行驗證、負責人統計與排序。
- [actions/server.py](/Users/tateru/Desktop/光寶/actions/server.py)：HTTP 路由、JSON 回應與錯誤處理。
- [actions/cli.py](/Users/tateru/Desktop/光寶/actions/cli.py)：接上 `report`、`serve`。

使用 Python 3.9.6 驗證：

- report／validate／deadline／extract：`180 passed, 1 deselected`
- 記憶體 handler 檢查：39 筆 HTTP 請求通過
- 完整 `.venv/bin/python -m pytest -q`：`2 failed, 183 passed, 1 deselected, 25 errors`

完整測試的失敗與錯誤全部源自沙箱禁止綁定 port（`PermissionError`）；server 實際連線測試仍需由外部環境驗收。未修改既有 validate／deadline／extract／llm 介面。