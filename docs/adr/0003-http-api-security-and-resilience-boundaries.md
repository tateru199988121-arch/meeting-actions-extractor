# ADR-0003：HTTP API 預設回環與防護邊界、錯誤分類重試與快取 TTL

- **狀態**：已採納
- **背景**：`serve` 端點直接連通付費 LLM API，若預設綁定 `0.0.0.0` 且缺乏身分驗證、限流或併發保護，將面臨未授權濫用與帳單失控風險；此外，對不可重試錯誤盲目重試或永久快取暫時性 API 失敗，皆會損害可靠性。

## 決策

1. **安全預設（Secure by Default）**：
   - `serve` 預設僅綁定 `127.0.0.1`，對外開放須顯式傳入 `--host`（如 `--host 0.0.0.0`）。
   - 內建可選 Bearer Token 驗證（`hmac.compare_digest`、`--api-token` / `ACTIONS_API_TOKEN`）、跨站 `Origin` 檢查（403）、每來源滑動視窗速率限制（429 + `Retry-After`）、併發上限 `BoundedSemaphore`（503）以及安全回應標頭（`X-Content-Type-Options`、`X-Frame-Options`、`Referrer-Policy`、`Content-Security-Policy`）。
   - `serve` 與 CLI 共用快取與 usage log，避免雙軌行為落差。
2. **錯誤分類與退避重試**：
   - 將 HTTP 400/401/403/404/422 標為 `retryable=False` 立即停止；將 429/5xx/timeout 標為 `retryable=True`，採指數退避＋抖動重試（真實模式預設基準 0.5 秒，mock 模式 0 秒）。
3. **快取 TTL 與失敗快取策略**：
   - 快取項目加入版本標記與 TTL 過期（`ACTIONS_CACHE_TTL`，預設 86400 秒）。
   - 暫時性 LLM API 故障（`retryable=True`）不寫入快取；確定性回應格式失敗仍受 TTL 規範寫入快取以維持批次重跑契約，必要時可以 `--no-cache` 略過。

## 取捨與後果

- **優點**：本機開發開箱安全、部署於容器或內網時可透過環境變數／旗標啟用多層防護，並防止暫時性網路抖動污染快取。
- **代價**：以標準庫 `ThreadingHTTPServer` 實作的記憶體限流器屬於單行程狀態，若未來水平擴展多副本，須於外層反向代理或共享儲存層接手限流與 TLS 終止。
