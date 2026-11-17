# CLAUDE.md：AI 工程師實作考試工作規則

考試：2026/11/22（日）08:15–15:00。題目、評分與現場規則永遠優先於本檔。
本檔與 todo.md 是準備用文件，不放進交付包。

## 分工：Claude 思考，Codex 動手

| 角色 | 誰 | 做什麼 | 不做什麼 |
|---|---|---|---|
| 裁判 | 我（人） | 讀題、定範圍與加分順序、看時鐘、親手跑 README 指令、按提交 | 不親手寫程式、不轉貼訊息 |
| 思考 | Claude Code | 拆需求表、選架構、定介面與資料格式、**先寫測試**、寫任務單並**直接用 Codex CLI 派工**、審 Codex 的 diff、跑測試判定紅綠、README、標記 todo、commit | 不寫產品實作碼（測試、設定、README 除外） |
| 工人 | Codex（由 Claude 用 `codex exec` 呼叫） | 照任務單寫實作讓測試變綠、修 bug | 不改測試、不改需求、不自行擴大範圍、不 commit |
| 獨立驗收 | Claude（每次開新對話） | 只拿題目和交付包，照 README 從零執行，逐條給分挑錯，唯讀 | 不改任何檔案 |

### 接力流程（每一條需求跑一次）

1. **Claude 寫測試**：依題目原文寫測試到 `tests/`，執行並確認是紅燈，紅燈輸出存到 `logs/`。
2. **Claude 寫任務單**：寫 `handoff/codex-task-NN.md`，內容固定包含：
   - 目標需求（照抄題目原文）
   - 要讓哪些測試變綠（檔名與測試名）
   - 可以改的檔案、不准改的檔案（`tests/` 一律不准改）
   - 介面簽名與資料格式
   - 完成條件：`.venv/bin/python -m pytest <路徑> -q` 全綠
   - 最後一句固定寫：「不要 commit，完成後回報改了哪些檔案與測試輸出」
3. **Claude 直接用 CLI 派工給 Codex**（不經過我轉貼）：

   ```bash
   test -f handoff/codex-task-NN.md && codex exec -C "$PWD" -s workspace-write -o logs/codex-NN.md - < handoff/codex-task-NN.md
   ```

   - `-s workspace-write`：只能寫專案資料夾。不准用 `--dangerously-bypass-approvals-and-sandbox`。
   - 可能超過 2 分鐘，用 Bash 工具的背景執行，等它結束的通知，不要輪詢。指令裡不要寫 `&`（那樣不會通知）。
   - 要裝套件、要連網的步驟由 Claude 先做好，Codex 只寫程式、跑測試。
   - 退回修正時沿用同一個 Codex 對話：`codex exec resume --last -c sandbox_mode="workspace-write" -o logs/codex-NN-fix.md - < handoff/codex-task-NN-fix.md`（resume 不吃 `-s`，不加 `-c` 會變唯讀；Codex 沙箱也不能綁 port，server 測試由 Claude 跑）
4. **Claude 審查**：讀 `logs/codex-NN.md`、看 `git diff`、親自跑全部測試（不信 Codex 的回報）、檢查有沒有偷改測試或寫死答案。
   - 綠燈且合理 → 在 todo.md 勾掉 → commit（見下方「標記與 commit」）。
   - 不過 → 寫 `codex-task-NN-fix.md` 退回，指出失敗測試與原因。
5. 同一個錯退回兩輪還沒好 → Claude 自己診斷根因寫進任務單，或改由 Claude 直接修。

## 標記與 commit（每做完一件就做）

- **做完一件就標記**：todo.md 裡對應的項目立刻改成 `[x]`，需求表的紅燈／綠燈／commit 欄也逐格勾。不要累積到最後一起勾。
- **做完就 commit**：Claude 自己判斷小段落，一個段落存檔一次。以下任一種都算一個段落：
  - 一條需求的測試寫好並確認紅燈（`test: 需求N 紅燈`）
  - 一條需求變綠燈（`feat: 需求N`）
  - 一次修正或重構跑完全綠（`fix:`／`refactor:`）
  - README、設定、package.sh 完成一段（`docs:`／`chore:`）
  - todo.md 時間表一格完成
- 標記和程式改動放同一個 commit，todo.md 永遠反映目前進度。
- commit 前跑一次 `.venv/bin/python -m pytest -q`；只有「測試紅燈」那種 commit 允許測試失敗，且失敗的只能是剛寫的新測試。
- 只有 Claude commit，Codex 不 commit。不 push，除非我說。

### 備援

- Codex CLI 不能用（沒額度、登入失效、`codex exec` 報錯）→ Claude 直接寫實作，仍然先測試後程式。
- Claude 不能用 → 我直接在終端機跑 Codex 全包，驗收改開新的 Codex 對話。
- Claude 對話中斷 → 開新對話說「接手」，先讀本檔、todo.md、`git log`、`handoff/` 最新任務單再動作。
- 網路不穩用手機熱點。

## 虛擬環境（必用）

- 開考第一步在專案根目錄建立：`python3 -m venv .venv`
- 所有 Python 指令一律透過 venv 執行：`.venv/bin/python`、`.venv/bin/pip`。**不准用系統 Python，不准 `pip install` 到全域。**
- 依賴寫進 `requirements.txt`（固定版本），安裝：`.venv/bin/pip install -r requirements.txt`
- 基本依賴：`openai`、`anthropic`、`google-genai`、`python-dotenv`、`pytest`。
- `.venv/`、`.env` 加入 `.gitignore`，不進交付包；README 寫明如何從零建立 venv。
- 給 Codex 的任務單也要寫明「用 `.venv/bin/python` 執行」。
- 有前端時 Node 依賴放專案內 `package.json`，用 `npm ci`／`npx`，不裝全域套件。

## TDD（必做）：先寫測試，再寫程式

順序不可顛倒：**紅 → 綠 → 重構 → commit**。

1. 先寫測試，跑一次看到**紅燈**（失敗原因必須是「功能還沒做」，不是語法或 import 錯誤）。
2. 才寫實作（交給 Codex），跑到**綠燈**。
3. 綠燈後才重構，重構完再跑一次全綠。
4. 每條需求綠燈就 commit 一次。

測試的標準：

- 測試從題目原文寫出，每條需求至少一個正常案例、一個異常案例（空輸入、格式錯、API 逾時／429 等）。
- 斷言檢查題目要的**結果**，不是只檢查沒報錯。
- 預設用 fake LLM，沒有 Key、沒有網路也能跑（閱卷環境不一定有）。
- 真實 API 測試另外標記（例如 `@pytest.mark.real`），預設不跑；mock 與真實結果分開記錄。
- 一行跑全部測試：`.venv/bin/python -m pytest -q`，輸出存 `logs/test-*.txt`。
- 沒有測試的程式碼不准 commit；實作碼不准為了過測試寫死答案。

## 架構選擇（第 8–12 分鐘跟需求表一起決定）

依題型選一種，不混用，不為了架構多寫抽象層。

| 題型 | 架構 | 怎麼切 |
|---|---|---|
| 資料處理、批次分類、摘要、報表 | Pipeline | 讀取 → 驗證清理 → LLM 處理 → 彙整 → 輸出，每段可單獨測試，段間用明確資料格式交接 |
| 有網頁或 API 介面的應用 | MVC（分層） | Model：資料與商業邏輯；Controller／路由：接收請求、呼叫 Model；View：畫面或 JSON。邏輯不寫在路由裡 |
| 畫面狀態多的互動介面 | MVVM | ViewModel 管狀態與動作，View 只顯示。簡單介面用 Streamlit 或單頁即可 |
| 會用工具的 agent | Agent loop + 工具層 | LLM 決定 → 呼叫工具 → 結果回 LLM，設最大步數；工具各自獨立並驗證輸入；agent 不直接碰資料庫 |
| 文件問答（RAG） | 兩條 pipeline | 建索引：載入 → 切段 → 向量化 → 存；查詢：檢索 → 組 prompt → 生成 → 附出處 |

不論哪種都要遵守：

- **LLM 包成一個介面**（`LLMClient`），有真實版和 fake 版，由建構子注入。換廠商、離線測試都只動這一處。
- **入口只做接線**：CLI 或伺服器入口只讀參數、組物件、呼叫核心。
- **設定集中**：Key、模型名稱、路徑從環境變數（`.env`）或單一設定檔讀，不寫死。
- **錯誤分層**：外部錯誤（逾時、429、格式錯）在介面層轉成自己的例外，核心只處理一種錯誤型別。
- **README「設計」一節 5 行講清楚**：哪種架構、為什麼、資料怎麼流，附 mermaid 或文字流程圖。

## 五條硬性規則（沒做到不准交）

1. 開考第一件事記開始鐘點（寫進 todo.md）。
2. 寫其他程式之前先做一次真實 API 呼叫，輸出存檔；凍結前再用真實 API 跑一次主流程，貼進 README。
3. 凍結前：每個子指令跑 `--help`；README 每個指令原樣執行一次。
4. README 逐句對照程式；引用的檔案都要在交付包裡。
5. 交付包只用 `package.sh` 產生，把 zip 完整路徑交給驗收者。

## 交付品質

- README 開頭放需求對照表：需求文字照抄題目，每條指向測試與實際輸出檔。
- 一行安裝（含建 venv）、一行執行、一行測試，照做就能重現。
- README 與程式一致；沒完成的老實寫「未完成」。
- 加分項獨立一節列出，附證據。
- 附一頁 AI 協作紀錄：Claude 思考／Codex 實作的分工、每條需求的紅綠燈證據、驗收抓到什麼。

## 其他規則

- 必做項全部驗證完之前不碰加分項。
- 加分項做壞了，10 分鐘內修不好就 revert。
- 最後 8 分鐘不改程式。
- Docker 這類要特殊環境的加分項排最後。
- 準備期文件（CLAUDE.md、todo.md、`handoff/`、提示詞）不放進交付包。

## 模擬考教訓（11/17，99／100，詳見 `檢討-2026-11-17-模擬考.md`）

- **評審的 mock 只有題目定義的欄位**：正確性不能依賴 LLM 多回的欄位（例如原句、期限原文）；那些只能當加分線索，沒有時也要依題目規則算對。
- **字面條件與合理行為衝突時選合理的**，README 寫明原因。例：失敗結果不快取（模擬考為了湊「第二次 0 次」而快取失敗，被扣 1 分）。
- **伺服器預設綁 `127.0.0.1`**，另給 `--host`；Docker 的 run 指令才用 `0.0.0.0`。範例與測試用 18xxx 這類少見 port，先 `lsof -iTCP:<port> -sTCP:LISTEN` 檢查。
- **先建介面樁**（`raise NotImplementedError`）再寫測試，紅燈才會是「還沒做」而不是 import error。
- **Codex 做需求 N 時，Claude 同時寫 N+1 的測試**；任務單把模糊地帶的決定寫死。
- **Codex 沙箱不能綁 port**：任務單寫明 server 測試由 Claude 驗；Claude 收件一定跑全部測試。
- **zsh 不拆 `$CMD`**：用函式 `A() { .venv/bin/python -m <pkg> "$@"; }`。
- **證據檔各用 `mktemp -d` 的新快取／暫存目錄**，避免前一步的狀態汙染數字。
- **`.env` 先確認位置**（模擬考時在 `~/Documents/ai工程師/exam-workspace/.env`），只列變數名稱、不印值；位置寫進 todo.md。
- **README 章節順序以題目規定為準**（題目要求第一節是執行方式時，需求對照表放進後面的章節）。
- **兩次獨立驗收都要做**：必做完成後一次、凍結前一次。模擬考第一次 76 分 → 修完 95 以上。

