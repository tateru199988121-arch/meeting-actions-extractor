# ADR-0001：採分階段管線架構與單一 LLM 客戶端介面

- **狀態**：已採納
- **背景**：本專案須同時提供批次 CLI（`validate`、`extract`、`report`、`diff`）與單筆 HTTP API（`serve`），且需支援切換不同 LLM 供應商（Anthropic／OpenAI 相容端點）與完全離線的自動化測試。

## 決策

1. **分階段純函式管線（Pipeline）**：將流程拆為 `read_lines → validate_lines → build_prompt → LLMClient.complete → parse_response → postprocess → report/diff`，各階段透過單純資料結構串接；`actions/server.py` 僅作為同一條抽取管線的 HTTP 轉接層，不複製商業邏輯。
2. **單一 `LLMClient` 抽象與 `str` 相容回傳結構**：所有供應商封裝於 `actions/llm.py` 的 `complete(meeting_id, system, user)`，回傳繼承 `str` 的 `LLMResponse`（同時攜帶 `input_tokens`、`output_tokens`、`model`），既不破壞既有字串契約，也能在 `--log` 紀錄真實 token 與估算成本。
3. **延遲載入非標準庫相依**：`python-dotenv` 僅在需要讀取 API 設定的 `extract`/`serve` 載入，使純離線指令（`validate`/`report`/`diff`）在僅具備 Python 標準庫的環境下也能直接執行。

## 取捨與後果

- **優點**：每個階段皆可獨立單元測試與替換 mock；CLI 與 HTTP 行為自然一致；不鎖定單一 LLM 供應商。
- **代價**：跨階段共用欄位（如快取、usage event）須在介面明確傳遞，新增供應商時須於 `actions/llm.py` 維護錯誤分類與定價表。
