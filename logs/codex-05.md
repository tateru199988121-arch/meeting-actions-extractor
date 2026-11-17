B2／B3／B4 已完成，未 commit。

修改檔案：

- [actions/cache.py](/Users/tateru/Desktop/光寶/actions/cache.py)：新增原子寫入的結果快取。
- [actions/extract.py](/Users/tateru/Desktop/光寶/actions/extract.py)：加入並行、呼叫回呼與次數統計，保留既有呼叫方式。
- [actions/cli.py](/Users/tateru/Desktop/光寶/actions/cli.py)：加入三個選項及 stdout `llm_calls`。
- [actions/llm.py](/Users/tateru/Desktop/光寶/actions/llm.py)：僅新增快取身分屬性及其計算。

測試結果：

- 指定兩份測試：`86 passed, 1 deselected`
- 排除 server 與 B5 web/diff：`215 passed, 1 deselected`
- 完整測試：`9 failed, 218 passed, 1 deselected, 36 errors`

完整測試尚未全綠：7 個失敗來自範圍外尚未實作的 B5 diff；其餘 2 個失敗及 36 個錯誤均為沙箱禁止綁定 port。未修改測試或其他禁止變更的檔案。