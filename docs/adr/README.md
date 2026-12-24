# 架構決策紀錄（ADR）

本目錄收錄 `meeting-actions-extractor` 的關鍵工程設計取捨，將「如何使用本工具」（`README.md`）與「為何這樣設計」（ADR）分離，便於維護與審查。

| 編號 | 標題 | 狀態 |
|---|---|---|
| [ADR-0001](0001-pipeline-architecture-and-llm-abstraction.md) | 採分階段管線架構與單一 LLM 客戶端介面 | 已採納 |
| [ADR-0002](0002-deterministic-deadline-and-evidence-grounding.md) | 相對期限與優先度由程式重算，並強化 Prompt 邊界與原句接地 | 已採納 |
| [ADR-0003](0003-http-api-security-and-resilience-boundaries.md) | HTTP API 預設回環與防護邊界、錯誤分類重試與快取 TTL | 已採納 |
