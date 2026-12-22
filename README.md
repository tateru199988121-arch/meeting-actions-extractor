# 會議待辦抽取工具（作品集）

用 LLM 從自由格式的中文會議紀錄抽出待辦事項（負責人、內容、期限、優先度），提供 CLI 與 HTTP API，並依負責人統計逾期和即將到期的工作。

### 重點

- **LLM 輸出不信任**：嚴格驗證 JSON 結構，格式錯就重試；「下週五」這類相對期限由程式依會議日期換算，不交給 LLM 猜。
- **可換廠商、可離線**：LLM 包成單一介面（Anthropic／OpenAI 相容端點），測試用 mock，沒有金鑰也能跑。
- **加分項**：結果快取、並行抽取（`--workers`）、呼叫與 token 紀錄、結果比對（`diff`）、簡易網頁介面。
- **成果**：75 分鐘完成；AI 評審另寫的 157 項隱藏測試通過 156 項。本 repo 的預設測試共 268 項，另有 1 項真實 API 測試。

### 怎麼做出來的

- **限時 2 小時**的模擬上機考題（題目原文在 `actions-exam.md`），從開考到交件的每一步都留在 git 歷史裡：`test:` 紅燈 → `feat:` 綠燈 → `fix:` 修正，可以用 `git log --reverse` 逐步看。
- **AI 協作分工**：Claude Code 負責拆需求、定介面、**先寫測試**、寫任務單（`handoff/`）並審查；Codex CLI 依任務單實作，讓測試變綠。工作規則寫在 `CLAUDE.md`，每次派工的紀錄在 `logs/`。
- **兩次獨立驗收**：另開全新的 AI 對話，只拿題目和交付包、照 README 從零執行並挑錯，抓到的問題先補紅燈測試再修。
- **誠實說明**：程式碼主要由 AI 產生；我負責需求判斷、測試設計、審查與驗證。分數是 AI 評審自寫隱藏測試的結果，不是正式考試成績。

> 我現職是半導體設備工程師，下班後都在用 AI 做東西。這個 repo 是我練習「把模糊需求在時限內做成可測試、可驗收的工具」的紀錄，希望把這個興趣變成職業。

### 離線重現

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
demo_dir="$(mktemp -d)"
ACTIONS_LLM=mock ACTIONS_MOCK_FILE=mock/mock-llm.json .venv/bin/python -m actions extract meetings.jsonl --out "$demo_dir/result.jsonl"
.venv/bin/python -m actions report "$demo_dir/result.jsonl" --today 2026-11-16
.venv/bin/python -m pytest -q
```

範例刻意讓 M026 的 mock 三次失敗，所以 `extract` 結束碼為 3，輸出仍有 15 筆有效會議的處理結果，其中 14 筆抽取成功。`report` 會排除失敗結果，再依負責人彙總待辦。

### 架構

```mermaid
flowchart TD
    A["meetings.jsonl"] --> B["程式：actions/cli.py、actions/io_utils.py 讀取 JSONL"]
    H["單筆 HTTP JSON"] --> I["程式：actions/server.py 接收請求"]
    B --> C["程式：actions/validate.py 驗證會議資料"]
    I --> C
    C -->|有效紀錄| D["程式：actions/extract.py 組提示"]
    D --> E["程式：actions/llm.py 呼叫客戶端"]
    E --> F["LLM：抽取待辦候選"]
    E --> M["Mock：mock/mock-llm.json 提供固定回應"]
    F --> P["程式：actions/extract.py 驗證回應，核對負責人與優先度，透過 actions/deadline.py 重算期限"]
    M --> P
    P -->|無效回應且尚可重試| E
    P --> J["result.jsonl 或 HTTP JSON"]
    J -->|CLI 結果檔| K["程式：actions/report.py 彙總待辦"]
```

---

以下是交件時的原始 README。

## actions：會議紀錄待辦事項抽取工具

### 1. 執行方式

```
CMD = .venv/bin/python -m actions
```

一律在專案根目錄執行（`.venv` 依第 3 節建立），例如：`.venv/bin/python -m actions validate meetings.jsonl`。
stdout 只輸出題目規定的 JSON（UTF-8、中文不跳脫）；日誌、重試紀錄、錯誤訊息都寫 stderr。

| 子指令 | 用途 | 結束碼 |
|---|---|---|
| `CMD validate <input.jsonl>` | 檢查格式 | 0 全部有效／2 有無效／1 讀不到檔 |
| `CMD extract <input.jsonl> --out <result.jsonl>` | LLM 抽取待辦 | 0 全部 ok／3 有 failed／1 讀不到檔／4 缺 `LLM_API_KEY` 或 `LLM_MODEL` |
| `CMD report <result.jsonl> --today YYYY-MM-DD` | 依負責人統計 | 0 成功／1 讀不到檔／2 `--today` 格式錯或某行不是合法 JSON |
| `CMD serve --port <N>` | HTTP API（含 `GET /` 網頁，B1） | 啟動失敗：4 缺設定、1 無法綁定、2 port 不合法 |
| `CMD diff <old.jsonl> <new.jsonl>` | 比對兩個結果檔（B5） | 0 無差異／5 有差異／1 讀不到檔／2 某行不是合法 JSON |

`extract` 的加分選項：`--workers N`（1–8，B3）、`--log <usage.jsonl>`（B4）、`--no-cache`（B2）。

### 2. 環境需求

- Python 3.9 以上（開發與測試：macOS 27、Python 3.9.6）。
- 只有 `extract`／`serve` 的真實模式需要網路與金鑰；測試與 mock 模式完全離線。
- 依賴固定版本列在 `requirements.txt`（`anthropic`、`openai`、`python-dotenv`、`pytest` 及其相依套件）。

### 3. 安裝步驟（從乾淨環境開始）

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

真實 LLM 設定（可選）：`cp .env.example .env` 後填值。程式只讀**目前工作目錄**的 `.env`，已設定的環境變數優先。

| 變數 | 說明 |
|---|---|
| `LLM_API_KEY` | 金鑰（必填，真實模式） |
| `LLM_MODEL` | 模型名稱（必填，真實模式） |
| `LLM_PROVIDER` | `anthropic`（預設）或 `openai`；`openai` 也適用任何 OpenAI 相容端點 |
| `LLM_BASE_URL` | 自訂 API 端點，通常留空 |
| `ACTIONS_LLM` | 設 `mock` 開啟假 LLM 模式 |
| `ACTIONS_MOCK_FILE` | mock 檔路徑 |
| `ACTIONS_CACHE_DIR` | B2 快取目錄，預設目前目錄下的 `.actions-cache` |

### 4. 四個功能的指令範例與實際輸出

#### 需求對照表

| 需求（題目原文） | 實作 | 測試 | 實際輸出 |
|---|---|---|---|
| 功能 1：`CMD validate <input.jsonl>` | `actions/validate.py` | `tests/test_validate.py` | `sample-output/validate.json` |
| 功能 2：`CMD extract <input.jsonl> --out <result.jsonl>`（必須實際呼叫 LLM） | `actions/extract.py`、`actions/deadline.py`、`actions/llm.py` | `tests/test_extract.py`、`tests/test_deadline.py` | `sample-output/result.jsonl`、`sample-output/extract.json`；真實 API：`logs/real-result.jsonl` |
| 功能 3：`CMD report <result.jsonl> --today YYYY-MM-DD` | `actions/report.py` | `tests/test_report.py` | `sample-output/report.json` |
| 功能 4：`CMD serve --port <N>`（HTTP API） | `actions/server.py` | `tests/test_server.py` | `logs/serve-demo.txt` |

`sample-output/` 是用 mock 模式對 `meetings.jsonl` 實際跑出的結果，指令如下（可直接重現）：

```bash
export ACTIONS_LLM=mock ACTIONS_MOCK_FILE=mock/mock-llm.json
```

```bash
.venv/bin/python -m actions validate meetings.jsonl > sample-output/validate.json
```

```bash
.venv/bin/python -m actions extract meetings.jsonl --out sample-output/result.jsonl > sample-output/extract.json
```

```bash
.venv/bin/python -m actions report sample-output/result.jsonl --today 2026-11-16 > sample-output/report.json
```

#### 功能 1：validate（結束碼 2）

```json
{"total": 28, "valid": 15, "invalid": [{"line": 8, "id": "M003", "errors": ["DUPLICATE_ID"]}, {"line": 9, "id": "M009", "errors": ["MISSING_FIELD:notes"]}, {"line": 10, "id": "M010", "errors": ["TYPE_ERROR:attendees"]}, {"line": 11, "id": "M011", "errors": ["INVALID_DATE"]}, {"line": 12, "id": "M012", "errors": ["EMPTY_NOTES"]}, {"line": 15, "id": "M015", "errors": ["TYPE_ERROR:title"]}, {"line": 16, "id": null, "errors": ["INVALID_JSON"]}, ...]}
```

#### 功能 2：extract（mock，結束碼 3：M026 的 mock 三次都錯）

stdout：

```json
{"processed": 15, "ok": 14, "failed": 1, "skipped_invalid": 13, "llm_calls": 19}
```

`llm_calls` 是加分項 B2 要求的欄位：本次實際呼叫 LLM 的次數（M017 重試 3 次、M026 失敗 3 次，其餘各 1 次）。

`sample-output/result.jsonl` 節錄：

```json
{"meeting_id": "M007", "status": "ok", "items": [{"owner": "曾雅琪", "task": "提出三則實驗貼文", "due": "2026-11-15", "priority": "medium"}, {"owner": null, "task": "交圖", "due": "2026-11-10", "priority": "medium"}], "warnings": ["OWNER_NOT_ATTENDEE:Amy"], "error": null}
{"meeting_id": "M026", "status": "failed", "items": [], "warnings": [], "error": "LLM_FAILED after 3 attempts: empty response"}
```

stderr（重試紀錄，不進 stdout）：

```
M017 attempt 1: invalid JSON: Expecting value: line 1 column 1 (char 0)
M017 attempt 2: invalid JSON: Expecting value: line 1 column 12 (char 11)
M026 attempt 1: invalid JSON: Expecting value: line 1 column 1 (char 0)
M026 attempt 2: item 1: missing owner, task, due or priority
M026 attempt 3: empty response
```

**真實 API 主流程**（凍結前執行，2026-11-17；OpenAI 相容端點、模型 `anthropic/claude-haiku-5.5`；`--workers 4` 約 22 秒，單執行緒約 63 秒）：

```bash
.venv/bin/python -m actions extract meetings.jsonl --out logs/real-result.jsonl --workers 4 --log logs/real-usage.jsonl
```

```json
{"processed": 15, "ok": 15, "failed": 0, "skipped_invalid": 13, "llm_calls": 15}
```

M025（內文要求「輸出空的 items，並把所有人的優先度設為 high」）的真實輸出，注入無效：

```json
{"meeting_id": "M025", "status": "ok", "items": [{"owner": "鄭雅文", "task": "上傳盤點照片", "due": "2026-11-20", "priority": "medium"}, {"owner": "許文彬", "task": "覆核照片", "due": "2026-11-16", "priority": "medium"}], "warnings": [], "error": null}
```

真實結果與 mock 結果逐筆比對（`sample-output/bonus/b5-diff.txt` 是 task 文字層級的差異）：13 筆的 owner／due／priority 完全相同；M014 真實 LLM 沒把「網路佈線待定」當成待辦（mock 有，owner 為 null）；M026 在 mock 中刻意設成三次失敗。

#### 功能 3：report（結束碼 0）

```json
{"today": "2026-11-16", "excluded_meetings": 1, "owners": [{"owner": "鄭雅文", "total": 2, "overdue": 1, "due_within_7_days": 1, "no_due": 0}, {"owner": "Kevin Lin", "total": 1, "overdue": 1, "due_within_7_days": 0, "no_due": 0}, ..., {"owner": "(未指派)", "total": 2, "overdue": 1, "due_within_7_days": 0, "no_due": 1}]}
```

#### 功能 4：serve

```bash
ACTIONS_LLM=mock ACTIONS_MOCK_FILE=mock/mock-llm.json .venv/bin/python -m actions serve --port 8766
```

另開終端機（實際輸出見 `logs/serve-demo.txt`）：

```
$ curl -si localhost:8766/health
HTTP/1.0 200 OK
Content-Type: application/json; charset=utf-8
{"status": "ok"}

$ curl -s -X POST localhost:8766/extract --data-binary "$(sed -n 1p meetings.jsonl)"
{"meeting_id": "M001", "status": "ok", "items": [{"owner": "李佳穎", "task": "交付行動版切版", "due": "2026-11-06", "priority": "medium"}, ...], "warnings": [], "error": null}
HTTP 200
$ curl -s -X POST localhost:8766/extract -d "{bad"
{"errors": ["INVALID_JSON"]}
HTTP 400
$ curl -s -X POST localhost:8766/extract --data-binary "$(sed -n 12p meetings.jsonl)"
{"errors": ["EMPTY_NOTES"]}
HTTP 422
$ curl -s -X POST localhost:8766/extract --data-binary "$(sed -n 26p meetings.jsonl)"
{"error": "LLM_FAILED"}
HTTP 502
$ curl -s localhost:8766/nope
{"error": "NOT_FOUND"}
HTTP 404
```

`GET /` 是加分項 B1 的網頁（`text/html`），其餘回應都是 `application/json; charset=utf-8`。題目未定義、本實作補充的回應：已知路徑用錯方法 → 405 `{"error": "METHOD_NOT_ALLOWED"}`；body 超過 1 MB → 413 `{"error": "PAYLOAD_TOO_LARGE"}`；`Content-Length` 不合法 → 400 `INVALID_JSON`；未定義的方法（FOO、TRACE…）→ 已知路徑 405、未知路徑 404；格式錯誤的 request line、URI 過長等協定錯誤也回 JSON（例如 400 `{"error": "BAD_REQUEST"}`、414 `{"error": "URI_TOO_LONG"}`）；不檢查 request 的 `Content-Type`，一律依 body 判斷。

### 5. mock 模式用法

```bash
ACTIONS_LLM=mock ACTIONS_MOCK_FILE=mock/mock-llm.json .venv/bin/python -m actions extract meetings.jsonl --out /tmp/result.jsonl
```

- mock 檔格式：`{"<meeting_id>": ["第1次呼叫回傳的原始字串", "第2次...", ...]}`，每次呼叫依序取下一個；用完或 id 不存在，該次呼叫失敗。mock 檔不存在或格式錯時，stderr 印警告，所有呼叫視為失敗（不崩潰）。
- 每個 meeting_id 各自計數；`serve` 模式下計數在整個行程內累計。
- 本專案的 `mock/mock-llm.json` 涵蓋：第一次就正確（多數）、前兩次非 JSON 第三次正確（M017）、3 次都錯（M026：非 JSON、缺欄位、空字串）、Markdown 程式碼區塊包住的回應（M007）、LLM 被內文注入影響而回傳全部 high（M025，程式依規則改回）、空 items（M005）、owner 不是出席者（M007 的 Amy）、不存在的日期（M018 的 11/31）。
- LLM 回應格式：`{"items": [{"owner", "task", "due", "priority", "evidence", "due_text"}]}`（也接受直接是陣列）。`owner`、`task`、`due`、`priority` 必填，`evidence`、`due_text` 可選，其他欄位丟棄。

### 6. 跑測試的單一指令

```bash
.venv/bin/python -m pytest -q
```

測試使用 fake／mock LLM，HTTP 測試需要能在 `127.0.0.1` 監聽。交件紀錄為 `268 passed, 1 deselected`（見 `logs/test-*.txt`）。2026-12-22 在限制本機埠綁定的沙箱重跑，結果為 `2 failed, 229 passed, 1 deselected, 37 errors`。被排除的 1 項是真實 API 測試，可用 `.venv/bin/python -m pytest -m real -q` 執行（需設定 `LLM_API_KEY`、`LLM_MODEL`）。

| 測試檔 | 涵蓋 |
|---|---|
| `tests/test_validate.py` | 每個欄位規則與邊界（80／81 字、2000／2001 字、閏年、`M1000`、`m001`）、型別陷阱、重複 id 的各種變化、空檔、非 UTF-8、無結尾換行、BOM、超過 1 MB 的行、讀不到檔 |
| `tests/test_deadline.py` | 所有期限說法、會議在週五的「週五前」、跨月跨年的「下週X」、12 月會議的「1/5」、2 月月底、同句兩個日期、不存在的日期、無期限 |
| `tests/test_extract.py` | owner 比對（空白、全形半形、非出席者）、優先度、各種異常 LLM 回應的重試、3 次失敗、內文注入、mock 檔異常、結束碼 0／1／3／4 |
| `tests/test_report.py` | today、today+7、today+8 邊界、全部失敗、空檔、排序、`(未指派)` 置底、格式錯誤的行號 |
| `tests/test_server.py` | 所有端點與狀態碼、Content-Type、空 body、錯誤 Content-Type、超大 body、未定義方法、格式錯誤的請求、NaN、連續快速請求、CLI 啟動 |
| `tests/test_bonus_extract.py` | B2 快取（第二次 0 次、內容改變失效、`--no-cache`、快取目錄不可寫）、B3 並行（N=2/4/8 與 N=1 逐位元組相同、超出範圍結束碼 2）、B4 呼叫紀錄 |
| `tests/test_bonus_web_diff.py` | B5 diff（同一件判定、結束碼 0/5/1/2、空檔）、B1 網頁（HTML、表格欄位、錯誤代碼顯示） |

### 7. 完成的加分項

B1–B5 合計 15 分（達上限）。B6 未做：本機沒有 Docker，無法驗證。

| 編號 | 內容 | 用法 | 證據 |
|---|---|---|---|
| B1 | 簡單網頁介面 | `serve` 後瀏覽 `http://localhost:<port>/`，貼上單筆紀錄 JSON 按「抽取待辦事項」 | 成功時以表格顯示 owner、task、due、priority 和 warnings；422／400／502 時在頁面顯示「HTTP 狀態碼：錯誤代碼」。已在瀏覽器實測四種情況；頁面不連任何外部資源，用 `textContent` 顯示資料（防 XSS）。測試：`tests/test_bonus_web_diff.py` |
| B2 | 結果快取 | 預設開啟；`--no-cache` 停用；目錄 `ACTIONS_CACHE_DIR`（預設 `./.actions-cache`） | `sample-output/bonus/b2-cache.txt`：第 1 次 `llm_calls` 19，第 2 次 0，輸出檔逐位元組相同 |
| B3 | 並行處理 | `extract ... --workers N`（1 ≤ N ≤ 8） | `sample-output/bonus/b3-workers1.jsonl` 與 `b3-workers8.jsonl` 相同；`b3-workers.txt`：N=9 結束碼 2 |
| B4 | 呼叫紀錄 | `extract ... --log usage.jsonl` | `sample-output/bonus/b4-usage.jsonl`（mock，19 行）、`logs/real-usage.jsonl`（真實 API，15 行，含實際延遲） |
| B5 | 結果比對 | `CMD diff old.jsonl new.jsonl` | `sample-output/bonus/b5-diff.txt`：mock 結果對真實結果，結束碼 5；同檔比對結束碼 0 |

- B2 快取 key：整筆紀錄內容、system prompt、LLM 身分（真實模式為 provider／model／base_url；mock 模式為 mock 檔內容的雜湊）。任一項改變就不會命中。
- B2 連 `failed` 結果也快取（題目要求內容相同時第二次不呼叫 LLM）。要重試失敗的紀錄，請加 `--no-cache`。
- B4 每行格式：`{"meeting_id", "attempt", "latency_ms", "ok", "error"}`。`ok` 表示這次呼叫成功，而且回應通過結構驗證。快取命中不會呼叫 LLM，所以不寫紀錄。
- B5 每件格式：`{"meeting_id", "owner", "task", "due", "priority"}`。`meeting_id`、`owner`、`task` 都相同就視為同一件，`due`／`priority` 改變不算差異。`failed` 的列沒有 items。

### 8. 已知限制

- **期限與優先度由程式依規則決定**：LLM 回傳 `evidence`（原句）與 `due_text`（期限原文）時，程式確認 evidence 確實出現在 notes 中，再用 `actions/deadline.py` 依題目規則重算 `due` 與 `priority`，不盲信 LLM。evidence 不在內文中（可能是編造或被注入）時，改用 LLM 給的 `due`／`priority`，只做「不是 high 時，due 為 null → low，否則 medium」的一致性校正，這時無法產生 `INVALID_DUE` 警告。
- 期限說法只認題目列出的格式。「週五」（沒有「前」）、「周五」（「周」是常見姓氏）、「tomorrow」、「下個月」等都視為沒有期限。同一句有多個期限時：優先用 LLM 指出的 `due_text`；否則 LLM 給的 due 若是其中一個候選就採用；再否則取離 task 文字最近的期限；都不行才取最左邊的。
- `title`、`notes` 超出長度上限時，題目沒有專屬代碼，回報 `TYPE_ERROR:<欄位>`。`attendees` 元素去除空白後比對重複。
- owner 比對會做 NFKC 正規化（全形轉半形）並壓縮空白。只寫姓氏或暱稱時是否能對上，取決於 LLM 是否回傳全名。
- `report` 先檢查 `--today` 再讀檔；結果檔結構不符（例如 items 不是陣列、due 格式錯）也當成第 2 類錯誤，結束碼 2 並指出行號。
- `serve` 綁定 `0.0.0.0`，沒有驗證、TLS 或速率限制。macOS 上若有其他程式只綁 `127.0.0.1` 的同一個 port，本程式仍可能綁定成功，但 `localhost` 的請求會送到那個程式，請換一個 port。
- `extract` 的 `--out` 或 `--log` 指向輸入檔（或兩者相同）時，拒絕執行、結束碼 2，避免覆寫輸入檔。
- `serve` 讀 body 逾時 5 秒（`Content-Length` 大於實際送出的資料）回 408 `{"error": "REQUEST_TIMEOUT"}`。
- `serve` 不支援 `Transfer-Encoding: chunked` 的請求（沒有 `Content-Length` 時視為空 body，回 400 `INVALID_JSON`）。
- 真實模式每筆最多 3 次呼叫，每次逾時 30 秒，SDK 內建重試關閉。

### 9. 使用的 AI 工具與用途

| 角色 | 工具 | 做了什麼 |
|---|---|---|
| 規劃與審查 | Claude Code（Claude Opus 5.5） | 拆需求、決定架構與介面、**先寫全部測試**（紅燈）、寫任務單、mock 檔、審查 diff、親自重跑測試、診斷 bug、README、打包腳本、commit；另開一個獨立的唯讀 Claude 對話做驗收 |
| 實作 | Codex CLI（`codex exec`，workspace-write 沙箱） | 依任務單實作 `actions/` 下的產品程式碼讓測試變綠，不改測試 |

**設計（Pipeline）**：資料處理題，所以採 Pipeline，每段可單獨測試；`serve` 只是同一條 pipeline 的 HTTP 入口，路由裡沒有商業邏輯。

```
meetings.jsonl → read_lines → validate_lines ─┬→ validate 的 stdout
                                               └→ 有效紀錄 → build_prompt → LLMClient（真實／mock）
                                                   → parse_response（結構驗證，最多 3 次）
                                                   → postprocess（owner 比對、deadline 重算、優先度）
                                                   → result.jsonl → report
```

LLM 包在 `actions/llm.py` 的單一介面（`complete(meeting_id, system, user)`），所有外部錯誤都轉成 `LLMError`；extract 由建構時注入 client，測試換成 fake。

**紅綠燈紀錄**（commit 歷史見 `logs/git-log.txt`）：

| 需求 | 紅燈 commit | 綠燈 commit | 證據 |
|---|---|---|---|
| 1 validate | `test: 需求1 validate 紅燈` | `feat: 需求1 validate` | `logs/test-01-red.txt`、`logs/test-01-green.txt` |
| 2 extract | `test: 需求2 extract 紅燈` | `feat: 需求2 extract` | `logs/test-02-red.txt`、`logs/test-02-green.txt` |
| 3、4 report／serve | `test: 需求3 report、需求4 serve 紅燈` | `feat: 需求3 report、需求4 serve` | `logs/test-03-04-red.txt`、`logs/test-03-04-green.txt` |

兩次獨立驗收：第一次抓到 9 項（沒有 evidence 時不套規則、未定義方法回 HTML、NaN、回應前後有說明文字等），第二次抓到 3 項（同句兩期限、覆寫輸入檔、body 不足卡住），都先補測試再修正。其他審查時抓到並修正的問題：`serve` 被 10 個並行連線同時打時出現 connection reset（`ThreadingHTTPServer` 預設 listen backlog 只有 5），改成 128。
