目前沙箱為 **唯讀**，本次未修改檔案、未 commit。已在記憶體確認以下修正通過 Python 3.9 語法與屬性檢查：

```diff
+class _Server(ThreadingHTTPServer):
+    request_queue_size = 128
+    daemon_threads = True
+    allow_reuse_address = True
+
+
 class _Handler(BaseHTTPRequestHandler):
```

`create_server` 改為：

```diff
-    server = ThreadingHTTPServer((host, port), _Handler)
-    server.daemon_threads = True
+    server = _Server((host, port), _Handler)
```

回歸測試無法啟動：唯讀環境禁止建立 pytest 暫存檔，輸出為 `FileNotFoundError: No usable temporary directory found`。修正仍待可寫環境套用及驗收。