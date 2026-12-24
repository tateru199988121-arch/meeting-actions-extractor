# 會議待辦抽取工具（meeting-actions-extractor）

用 LLM 從自由格式的中文會議紀錄抽取待辦事項（負責人、內容、期限、優先度），提供 CLI 與 HTTP API（含簡易網頁介面），並依負責人彙總逾期與即將到期的工作。

## 核心特色

- **不盲信 LLM 輸出**：嚴格驗證 JSON 結構，格式錯誤自動重試；「下週五」「本月底」等相對期限與優先度由程式依會議日期重算，不交給模型猜測。
- **Prompt 注入與幻覺防線**：以隨機 nonce 標籤 `<notes_<hex>>` 包裹會議內容防範 `</notes>` 逃逸；若 LLM 回傳不存在於原文的偽造 `evidence` 且無法唯一回推原句，強制降級（`due=null`、`priority="low"`）並加註 `UNGROUNDED_EVIDENCE` 警告。未提供 `evidence`（或去標點後少於 2 字）時可能保留期限與優先度，只加警告。
- **多廠商切換與完全離線測試**：單一 `LLMClient` 介面支援 Anthropic 與 OpenAI 相容端點；內建 mock 模式與黃金評測集，無金鑰也能執行完整流程與測試。
- **安全預設與可維運性**：`serve` 預設綁定 `127.0.0.1`（可用 `--host` 調整），提供 Bearer Token 驗證、跨站 `Origin` 檢查、每來源速率限制、併發上限、安全回應標頭、快取 TTL、錯誤分類退避重試，以及含 `input_tokens`、`output_tokens`、`estimated_cost_usd` 的 JSONL 呼叫紀錄。
- **零外部相依的離線指令**：延遲載入 `python-dotenv`，純離線子指令（`validate`、`report`、`diff`）僅需 Python 標準函式庫即可執行。

## 快速開始（離線重現）

需求：Python 3.12+（CI 驗證環境為 Python 3.12）。

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt

demo_dir="$(mktemp -d)"
.venv/bin/python -m actions validate meetings.jsonl
ACTIONS_LLM=mock ACTIONS_MOCK_FILE=mock/mock-llm.json \
  .venv/bin/python -m actions extract meetings.jsonl --out "$demo_dir/result.jsonl" --log "$demo_dir/usage.jsonl"
.venv/bin/python -m actions report "$demo_dir/result.jsonl" --today 2026-11-16
.venv/bin/python -m eval.run_eval --offline
.venv/bin/python -m pytest -q
```

> 說明：`mock/mock-llm.json` 刻意讓 `M026` 三次失敗，因此 `extract` 結束碼為 `3`，但輸出仍包含 15 筆有效會議結果（14 筆 `ok`、1 筆 `failed`）；`report` 會自動排除失敗會議再彙總。完整範例輸出可參考 `sample-output/`。

## CLI 使用者手冊

所有指令皆以 `python -m actions <subcommand>` 執行（stdout 僅輸出 UTF-8 JSON，不跳脫中文；結構化日誌與錯誤訊息一律寫入 stderr）：

| 子指令 | 用途 | 結束碼 |
|---|---|---|
| `python -m actions validate <input.jsonl>` | 驗證輸入 JSONL 格式與欄位規則 | `0` 全部有效 / `2` 有無效紀錄 / `1` 讀檔失敗 |
| `python -m actions extract <input.jsonl> --out <result.jsonl>` | 抽取有效會議的待辦事項 | `0` 全部成功 / `3` 含失敗紀錄 / `1` 讀寫失敗 / `2` 參數不合法 / `4` 缺少 LLM 設定 |
| `python -m actions report <result.jsonl> --today YYYY-MM-DD` | 依負責人統計逾期與 7 日內到期項目 | `0` 成功 / `1` 讀檔失敗 / `2` `--today` 或輸入結構不合法 |
| `python -m actions diff <old.jsonl> <new.jsonl>` | 比對兩份結果檔的新增／移除待辦（嚴格驗證 `meeting_id`/`task`/`priority`） | `0` 無差異 / `5` 有差異 / `1` 讀檔失敗 / `2` 格式或欄位不合法 |
| `python -m actions serve --port <N>` | 啟動 HTTP API 與 `GET /` 簡易網頁 | 啟動失敗：`4` 缺設定 / `1` 無法綁定 / `2` 參數不合法 |

### 常用選項

- **`extract`**：
  - `--workers N`：並行處理數（`1`–`8`，預設 `1`），輸出順序固定與單執行緒逐位元組一致。
  - `--log <usage.jsonl>`：寫入每次 LLM 呼叫紀錄，每行欄位為 `{"meeting_id", "attempt", "latency_ms", "ok", "error", "model", "input_tokens", "output_tokens", "estimated_cost_usd"}`（快取命中不會呼叫 LLM，不寫入紀錄）。
  - `--no-cache`：停用結果快取。
- **`serve`**：
  - `--host <addr>`：監聽位址，預設 `127.0.0.1`；對區網或容器開放請顯式傳入 `--host 0.0.0.0` 並搭配 Token 與反向代理 TLS。
  - `--api-token <token>`：啟用 `POST /extract` 的 `Authorization: Bearer <token>` 驗證（覆蓋 `ACTIONS_API_TOKEN`）。
  - `--rate-limit <N>`：每來源每分鐘最大 `POST /extract` 次數（預設 `60`，超限回 `429` 與 `Retry-After`）。
  - `--max-concurrency <N>`：最大同時抽取數（預設 `8`，超限逾時回 `503`）。
  - `--no-cache` / `--log <usage.jsonl>`：與 CLI 共用快取與呼叫紀錄。

### Mock 模式

```bash
ACTIONS_LLM=mock ACTIONS_MOCK_FILE=mock/mock-llm.json \
  .venv/bin/python -m actions extract meetings.jsonl --out /tmp/result.jsonl
```

- Mock 檔格式為 `{"<meeting_id>": ["第1次回應原文", "第2次回應原文", ...]}`，依序消費；`mock/mock-llm.json` 涵蓋首次成功、重試後成功（M017）、三次失敗（M026）、Markdown 程式碼區塊（M007）、內文注入（M025）、空待辦（M005）、非出席者（M007 的 Amy）與不存在日期（M018 的 11/31）。

## HTTP API 端點

啟動範例：

```bash
ACTIONS_LLM=mock ACTIONS_MOCK_FILE=mock/mock-llm.json \
  .venv/bin/python -m actions serve --port 8766
```

| 端點 | 說明 | 常見狀態碼 |
|---|---|---|
| `GET /` | 內建單頁測試介面（純原生 HTML/JS，不連外部資源，以 `textContent` 防 XSS，支援可選 Token 輸入） | `200` |
| `GET /health` | 健康檢查，回傳 `{"status": "ok"}`（不受 API Token 驗證阻擋） | `200` |
| `POST /extract` | 送入單筆會議 JSON 並回傳抽取結果 | `200` 成功、`400` 無效 JSON、`401` Token 缺失／錯誤、`403` 跨站 Origin 拒絕、`408` 讀取逾時、`413` 超過 1 MB、`422` 欄位驗證失敗、`429` 超過速率限制、`502` LLM 失敗、`503` 超過併發上限 |

所有回應皆附帶安全標頭：`X-Content-Type-Options: nosniff`、`X-Frame-Options: DENY`、`Referrer-Policy: no-referrer` 與 `Content-Security-Policy`。已知路徑使用錯誤方法回 `405`，未知路徑回 `404`。

## 環境變數設定

真實 LLM 模式可複製 `.env.example` 為 `.env` 並填入設定（僅讀取目前工作目錄的 `.env`，已匯出的環境變數優先）：

| 變數 | 說明 |
|---|---|
| `LLM_API_KEY` | LLM API 金鑰（真實模式必填） |
| `LLM_MODEL` | 模型名稱（真實模式必填） |
| `LLM_PROVIDER` | `anthropic`（預設）或 `openai`（適用所有 OpenAI 相容端點） |
| `LLM_BASE_URL` | 自訂 API 端點（可留空） |
| `LLM_TIMEOUT` | 單次 LLM 呼叫逾時秒數（預設 `30`） |
| `LLM_MAX_TOKENS` | 單次回應最大 token 數（預設 `2000`） |
| `LLM_INPUT_COST_PER_1M` / `LLM_OUTPUT_COST_PER_1M` | 自訂每百萬 input/output tokens 單價（USD）；未設定時依內建定價表估算 |
| `ACTIONS_LLM` | 設為 `mock` 啟用離線 mock 模式 |
| `ACTIONS_MOCK_FILE` | mock 回應 JSON 檔路徑 |
| `ACTIONS_CACHE_DIR` | 快取目錄（預設 `./.actions-cache`） |
| `ACTIONS_CACHE_TTL` | 快取存活秒數（預設 `86400`，設 `0` 表示不過期） |
| `ACTIONS_RETRY_BACKOFF_BASE` | 暫時性錯誤指數退避基準秒數（真實模式預設 `0.5`，mock 模式 `0`） |
| `ACTIONS_API_TOKEN` | 設定後 `POST /extract` 須攜帶 `Authorization: Bearer <token>` |
| `ACTIONS_MAX_CONCURRENCY` | `serve` 最大同時抽取數（預設 `8`） |
| `ACTIONS_RATE_LIMIT` | `serve` 每來源每分鐘最大請求數（預設 `60`） |
| `ACTIONS_ALLOWED_ORIGINS` | 逗號分隔的額外允許跨站 `Origin` 白名單（預設僅允許同源） |
| `ACTIONS_LOG_LEVEL` | stderr 結構化 JSON 日誌等級（預設 `INFO`） |

## 容器部署與自動化評測

### Docker

專案提供非 root 執行、內建 `/health` `HEALTHCHECK` 的 `Dockerfile`（Python 3.12-slim）與 `.dockerignore`，執行期依賴固定於 `requirements.txt`：

```bash
docker build -t meeting-actions-extractor .
docker run --rm -p 127.0.0.1:8766:8000 \
  -e ACTIONS_LLM=mock -e ACTIONS_MOCK_FILE=mock/mock-llm.json \
  meeting-actions-extractor
```

### 自動化評測集（`eval/`）

`eval/golden.jsonl` 包含 10 筆黃金測試案例（涵蓋多待辦、無待辦、跨年期限、Prompt 注入、`</notes>` 逃逸、偽造 `evidence`、同句多期限、無效日期、非出席者、英文期限與月底換算），可自動計算 Precision、Recall、F1、注入防禦率、延遲、token 與估算成本：

```bash
# 離線基準驗證
.venv/bin/python -m eval.run_eval --offline

# 使用真實 LLM API 跑分（需設定 LLM_API_KEY 與 LLM_MODEL）
.venv/bin/python -m eval.run_eval
```

## 測試與品質閘門

```bash
.venv/bin/ruff check actions eval
.venv/bin/mypy actions eval
.venv/bin/python -m pytest -q --cov=actions --cov-report=term-missing --cov-fail-under=85
```

- 預設測試使用 fake／mock LLM（另附 1 項 `real` 標記測試，可透過 `pytest -m real -q` 以真實金鑰執行）。
- GitHub Actions（`.github/workflows/test.yml`）於 Python 3.12 自動執行 `ruff`、`mypy` 與 `pytest-cov`（覆蓋率門檻 85%）。

## 架構與工程決策

```mermaid
flowchart TD
    A["meetings.jsonl"] --> B["actions/cli.py & actions/io_utils.py"]
    H["單筆 HTTP JSON"] --> I["actions/server.py"]
    B --> C["actions/validate.py 驗證紀錄"]
    I --> C
    C -->|有效紀錄| D["actions/extract.py 隨機 nonce 提示"]
    D --> E["actions/llm.py 單一介面（真實 / Mock）"]
    E --> P["結構驗證、原句接地、actions/deadline.py 期限重算"]
    P -->|可重試錯誤| E
    P --> J["result.jsonl 或 HTTP JSON"]
    J --> K["actions/report.py & actions/diff.py"]
```

核心設計取捨（管線與 LLM 抽象、期限與注入防禦、HTTP 安全與快取策略）另獨立收錄於 [`docs/adr/`](docs/adr/README.md)：

- [ADR-0001：分階段管線架構與單一 LLM 客戶端介面](docs/adr/0001-pipeline-architecture-and-llm-abstraction.md)
- [ADR-0002：相對期限重算、隨機邊界與原句接地](docs/adr/0002-deterministic-deadline-and-evidence-grounding.md)
- [ADR-0003：HTTP API 安全預設、錯誤分類重試與快取 TTL](docs/adr/0003-http-api-security-and-resilience-boundaries.md)

## 開發過程紀錄

本專案起初為限時 2 小時模擬上機考的實作練習，透過 AI 協作（測試先行：紅燈 → 實作綠燈 → 獨立審查修正）完成初版，後續再進行安全、可維運性與工程基礎建設強化。程式碼主要由 AI 在人工需求判斷、介面審查與實測驗收下產出。

為維持公開 repo 整潔，早期模擬考與派工期間產生的內部紀錄檔（如 `logs/`、`handoff/`、考題與檢討筆記等）已自工作樹移除；**AI 協作過程紀錄保留在 git 歷史**，可用 `git log --reverse` 追溯完整紅綠燈與修正脈絡。

## 已知限制

- `evidence` 只比對是否出自原文，不判斷與待辦是否相關：原文中真有但無關的短字串仍會被當成依據，不加警告。
- 期限解析以明確定義的中英文格式為準（例如「下週五」「本月底」「11/15」）；「tomorrow」「下個月」等非規範說法視為無期限。
- owner 比對採用 NFKC 正規化與空白壓縮；原文僅提姓氏或暱稱時，是否對應出席者取決於 LLM 是否還原全名。
- `serve` 單次請求上限 1 MB、讀取 body 逾時 5 秒（回 `408`），不支援 `Transfer-Encoding: chunked`；內建速率限制為單行程記憶體狀態，多副本部署建議交由外層反向代理處理限流與 TLS。
- 真實模式每筆最多重試 3 次（關閉 SDK 內建重試，由 `actions/extract.py` 統一分類處理）；400/401/403/404/422 立即停止，429/5xx/timeout 採指數退避＋抖動，且暫時性 API 故障不寫入快取。
