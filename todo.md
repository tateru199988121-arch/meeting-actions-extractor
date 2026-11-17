# TODO：AI 工程師實作考試

考試：2026/11/22（日）08:15–15:00，提早 10 分鐘到。工作規則見 CLAUDE.md。
做完一項立刻改成 `[x]`，並跟著那段改動一起 commit。

## 考前（11/17–11/21）

- [x] 寫好 CLAUDE.md 與 todo.md，建 git repo 並第一次 commit
- [x] 確認 Codex CLI 可用（`codex --version` → 0.169.0）
- [x] 試跑一次 `codex exec -C "$PWD" -s workspace-write -o logs/codex-test.md "回覆 OK"`，確認登入與額度（11/17 通過：gpt-6.1-sol，回覆 OK）
- [ ] Claude Code、Codex 用自己帳號登入，確認可用
- [x] 確認 `python3 --version`、`node -v`、`npm -v` 都有版本號（11/17：Python 3.9.6、node 26.13.0、npm 11.20.0）
- [x] 練一次：`python3 -m venv .venv` → `.venv/bin/pip install openai anthropic google-genai python-dotenv pytest`
- [ ] 骨架備好：`LLMClient` 介面（真實版 + fake 版）、`tests/`、`package.sh`、README 範本
- [x] 練一次接力（11/17 模擬考 `actions`，99／100，見 `檢討-2026-11-17-模擬考.md`）：Claude 寫測試（紅）→ 任務單 → Claude 用 `codex exec` 派工 → Codex 實作（綠）→ Claude 審查 → 勾 todo → commit
- [ ] 筆電 email 登入，確認能收信、下載附件（資料與 API Key 現場寄送）
- [ ] 開考前封存模擬考產物（`actions/`、`tests/`、`README.md`、`mock/`、`sample-output/` 等），資料夾只留 CLAUDE.md、todo.md、檢討檔、package.sh；todo.md 的時間表、需求表、加分表重置成空白
- [ ] 確認 `.env` 放哪裡（模擬考時在 `~/Documents/ai工程師/exam-workspace/.env`），當天 Key 寫進專案根目錄的 `.env` 或記下路徑
- [ ] 考前兩天不重度演練

## 考試當天早上

- [ ] 帶：身分證或健保卡、筆電、電源線、外套
- [ ] 確認 Claude Code 與 Codex 額度
- [ ] 手機熱點可用

## 考場時間表（以 120 分鐘計，實際時間不同就等比例縮放）

開始鐘點：`21:12`（2026-11-17 模擬考，以 120 分鐘計）

| 分鐘 | 動作 | 過關條件 | 完成 |
|---|---|---|---|
| 0–8 | 記開始鐘點；建 `.venv` 並裝依賴；讀信、資料存 `data/raw/`、Key 寫進 `.env`；依 Key 格式判斷廠商，做最小真實呼叫並存檔；讀題兩遍 | 真實呼叫成功，能不看題目講出每條必做項 | [x] |
| 8–12 | 題目全文貼給 Claude，核對需求表與架構選擇 | 需求表與題目逐條對上，架構已決定 | [ ] |
| 12–40 | 逐條需求：Claude 寫測試（紅）→ commit → `codex exec` 派工 → Codex 實作（綠）→ Claude 審查 → 勾 todo → commit | L1：真實輸入跑出正確輸出 | [x] |
| 40–60 | 補齊必做與異常處理（同樣先測試），README 初版，跑 `package.sh` | L2：`package.sh` PASS | [x] |
| 60–65 | 第一次驗收（開新 Claude 對話，唯讀）；決定加分項順序（分高、省時先做） | 拿到問題清單 | [x] |
| 65–95 | 修阻斷問題，依序做加分項，每項先測試、通過就 commit | 每項有測試、README 有一列 | [x] |
| 95–105 | 凍結：真實 API 跑主流程、`--help` 全跑、README 定稿、第二次驗收 | L3 | [x] |
| 105–112 | 只修會讓評審跑不起來的問題 | `package.sh` PASS | [ ] |
| 112–120 | 提交，確認成功，截圖 | 看到成功畫面 | [ ] |

## 需求表（開考後由 Claude 填）

架構：Pipeline（讀檔 → validate → LLM 抽取 → 後處理 → report），serve 只是同一條 pipeline 的 HTTP 入口。
真實 API：`.env` 在 `~/Documents/ai工程師/exam-workspace/.env`（openai 相容端點、anthropic/claude-haiku-5.5）。21:5x 對 M001 真實呼叫成功，輸出 `logs/real-api-01.txt`，3 筆待辦與預期一致。

| # | 需求（照抄題目） | 測試檔 | 紅燈 | 綠燈 | commit |
|---|---|---|---|---|---|
| 1 | `CMD validate <input.jsonl>` 檢查格式、錯誤代碼、結束碼 0/2/1 | tests/test_validate.py | [x] | [x] | [x] |
| 2 | `CMD extract <input.jsonl> --out <result.jsonl>` LLM 抽取、期限換算、優先度、重試 3 次、結束碼 0/3/1/4 | tests/test_deadline.py、tests/test_extract.py | [x] | [x] | [x] |
| 3 | `CMD report <result.jsonl> --today YYYY-MM-DD` 依負責人統計、排序、結束碼 0/1/2 | tests/test_report.py | [x] | [x] | [x] |
| 4 | `CMD serve --port <N>` /health、/extract（200/400/422/502）、404、Content-Type | tests/test_server.py | [x] | [x] | [x] |

## 加分項（必做全綠後才開始）

| # | 加分項 | 分數 | 預估時間 | 測試 | 完成 |
|---|---|---|---|---|---|
| B2 | 結果快取 `llm_calls`、`--no-cache` | 3 | 10 分 | tests/test_bonus_extract.py | [x] |
| B3 | 並行 `--workers N` | 3 | 5 分 | tests/test_bonus_extract.py | [x] |
| B4 | 呼叫紀錄 `--log` | 2 | 5 分 | tests/test_bonus_extract.py | [x] |
| B5 | `CMD diff` | 3 | 10 分 | tests/test_bonus_web_diff.py | [x] |
| B1 | `GET /` 網頁介面 | 4 | 15 分 | tests/test_bonus_web_diff.py | [x] |
| B6 | Dockerfile | 2 | 本機沒有 Docker 無法驗證；B1–B5 已達 15 分上限，不做 | — | [ ] |

## 交件前檢查（沒做到不准交）

- [x] 開始鐘點有記
- [x] 開考時真實 API 呼叫有存檔（已存 logs/real-api-01.txt）；凍結前真實主流程輸出已貼進 README
- [x] 每個子指令跑過 `--help`；README 每個指令原樣執行過
- [x] 全部測試一行跑完全綠，輸出存 `logs/`
- [x] 沒有 Key、沒有網路也能跑（fake 模式）
- [x] README：需求對照表、設計 5 行 + 流程圖、加分項一節、AI 協作紀錄、未完成項老實寫
- [x] README 從零建 venv 的指令可用
- [x] 交付包只用 `package.sh` 產生；不含 `.venv/`、`.env`、CLAUDE.md、todo.md、`handoff/`
- [x] `git status` 乾淨，todo.md 已勾到最新
- [ ] 最後 8 分鐘沒有改程式
