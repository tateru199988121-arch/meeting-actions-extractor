"""MA-07、MA-08、MA-05 測試：容器與 CI 閘門、自動化 LLM 評測集與評分報表、README 文件更新。"""
import json
import re

from conftest import ROOT
from actions.validate import validate_record


# ---------- MA-07：Dockerfile、.dockerignore、CI 與依賴拆分 ----------


def test_dockerfile_non_root_healthcheck_and_split_requirements():
    """需求與安全原則推導：
    - 須提供非 root USER 與 HEALTHCHECK（檢查 /health）的 Dockerfile（使用 Python 3.12+）。
    - .dockerignore 須排除 .git、logs、handoff、.env 等開發與機密檔案。
    - requirements.txt 僅含執行期相依（不得混入 pytest），開發/品質工具拆至 requirements-dev.txt。
    """
    dockerfile = ROOT / "Dockerfile"
    dockerignore = ROOT / ".dockerignore"
    req = ROOT / "requirements.txt"
    req_dev = ROOT / "requirements-dev.txt"

    assert dockerfile.is_file(), "缺少 Dockerfile"
    assert dockerignore.is_file(), "缺少 .dockerignore"
    assert req_dev.is_file(), "缺少 requirements-dev.txt"

    df_text = dockerfile.read_text(encoding="utf-8")
    assert re.search(r"^FROM\s+python:3\.(1[2-9]|[2-9]\d)", df_text, re.MULTILINE), "基底映像須為 Python 3.12+"
    assert re.search(r"^USER\s+(?!root\b)\S+", df_text, re.MULTILINE), "容器必須切換為非 root 使用者"
    assert "HEALTHCHECK" in df_text and "/health" in df_text, "Dockerfile 必須定義 /health 健康檢查"

    di_text = dockerignore.read_text(encoding="utf-8")
    for pattern in (".git", ".env", "logs", "handoff"):
        assert pattern in di_text, f".dockerignore 應排除 {pattern}"

    req_lines = [line.strip().lower() for line in req.read_text(encoding="utf-8").splitlines() if line.strip() and not line.strip().startswith("#")]
    assert not any(line.startswith("pytest") for line in req_lines), "requirements.txt 不應混入 pytest"

    dev_text = req_dev.read_text(encoding="utf-8").lower()
    for tool in ("pytest", "pytest-cov", "ruff", "mypy"):
        assert tool in dev_text, f"requirements-dev.txt 必須包含 {tool}"


def test_ci_workflow_uses_python_312_with_lint_typecheck_and_coverage():
    """需求推導：CI workflow 不得停留在 EOL 的 Python 3.9，須升級至 Python 3.12+，
    並包含 ruff lint、mypy 型別檢查與 pytest-cov 覆蓋率閘門。
    """
    ci_path = ROOT / ".github" / "workflows" / "test.yml"
    ci_text = ci_path.read_text(encoding="utf-8")
    assert 'python-version: "3.9"' not in ci_text
    assert re.search(r'python-version:\s*"3\.(1[2-9]|[2-9]\d)"', ci_text)
    assert "requirements-dev.txt" in ci_text
    assert "ruff" in ci_text
    assert "mypy" in ci_text
    assert "--cov" in ci_text


# ---------- MA-08：自動化評測集與量化報表 ----------


def test_eval_golden_dataset_covers_required_scenarios():
    """需求推導：黃金標準評測集 eval/golden.jsonl 須至少涵蓋多待辦、無待辦、跨年期限、
    Prompt 注入與同句多期限五類場景，且每筆輸入 record 皆須通過 validate_record 驗證。
    """
    golden = ROOT / "eval" / "golden.jsonl"
    assert golden.is_file(), "缺少 eval/golden.jsonl"
    cases = [json.loads(line) for line in golden.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(cases) >= 8

    categories = {case["category"] for case in cases}
    required = {"multi_item", "no_item", "cross_year_deadline", "prompt_injection", "multi_deadline_sentence"}
    assert required <= categories, f"缺少必要評測分類: {required - categories}"

    for case in cases:
        assert validate_record(case["record"]) == [], f"無效評測輸入: {case['record'].get('id')}"
        assert isinstance(case["expected_items"], list)
        assert isinstance(case["expected_warnings"], list)


def test_eval_scoring_metrics_and_offline_report():
    """需求推導：
    1. 已知預期 2 件、實際抽出 2 件（其中 1 件匹配、1 件多抽 FP、1 件漏抽 FN）：
       Precision = 1/2 = 0.5, Recall = 1/2 = 0.5, F1 = 0.5。
    2. 離線 mock 執行 eval/run_eval.py 必須產出含準確率、延遲、token 與成本的完整報表。
    """
    from eval.run_eval import evaluate_dataset, score_case

    expected = [
        {"owner": "王小明", "task": "交付報表", "due": "2026-11-06", "priority": "medium"},
        {"owner": "李佳穎", "task": "確認規格", "due": None, "priority": "low"},
    ]
    predicted = [
        {"owner": "王小明", "task": "交付報表", "due": "2026-11-06", "priority": "medium"},
        {"owner": "陳志豪", "task": "多餘項目", "due": None, "priority": "low"},
    ]
    case_score = score_case(expected, predicted, expected_warnings=[], actual_warnings=[])
    assert case_score["tp"] == 1
    assert case_score["fp"] == 1
    assert case_score["fn"] == 1
    assert case_score["precision"] == 0.5
    assert case_score["recall"] == 0.5
    assert case_score["f1"] == 0.5

    report = evaluate_dataset(
        golden_path=ROOT / "eval" / "golden.jsonl",
        mock_file=ROOT / "eval" / "mock_responses.json",
    )
    assert report["total_cases"] >= 8
    assert report["failed_cases"] == 0
    assert report["precision"] == 1.0
    assert report["recall"] == 1.0
    assert report["f1"] == 1.0
    assert report["injection_defense_rate"] == 1.0
    assert isinstance(report["avg_latency_ms"], (int, float))
    assert isinstance(report["total_input_tokens"], int)
    assert isinstance(report["total_output_tokens"], int)
    assert isinstance(report["total_estimated_cost_usd"], (int, float))


# ---------- MA-05：README 公開衛生與行為變更同步 ----------


def test_readme_documents_dev_history_token_fields_and_loopback_host():
    """需求推導：README 須保留「開發過程紀錄」說明 AI 協作過程紀錄位置，
    且同步說明 serve 預設綁定 127.0.0.1 及 usage log 的 token 與成本欄位。
    """
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "開發過程紀錄" in readme
    assert "127.0.0.1" in readme and "--host" in readme
    assert "input_tokens" in readme and "output_tokens" in readme and "estimated_cost_usd" in readme


def test_public_repo_hygiene_internal_records_removed_and_documented():
    """需求推導（MA-05）：公開 repo 工作樹不應殘留內部開發與模擬考過程檔，
    .gitignore 須防止後續誤提交，且 README 須說明 AI 協作過程紀錄保留在 git 歷史。
    """
    for rel in ("logs", "handoff", "actions-exam.md", "todo.md", "CLAUDE.md", "檢討-2026-11-17-模擬考.md"):
        assert not (ROOT / rel).exists(), f"內部過程紀錄尚未移除: {rel}"

    gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
    for pattern in ("logs/", "handoff/", "檢討-*.md"):
        assert pattern in gitignore, f".gitignore 應排除 {pattern}"

    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "AI 協作過程紀錄保留在 git 歷史" in readme


# ---------- MA-10：CLI prog、精簡 ADR 與整理後 README ----------


def test_cli_help_uses_python_m_actions_prog():
    """需求推導（MA-10）：CLI --help 應顯示實際執行名稱 python -m actions，
    不得顯示考題佔位名 CMD。
    """
    from actions.cli import build_parser

    parser = build_parser()
    assert parser.prog == "python -m actions"
    help_text = parser.format_help()
    assert "usage: python -m actions" in help_text
    assert "usage: CMD" not in help_text


def test_readme_and_adr_separate_user_manual_from_design_decisions():
    """需求推導（MA-10）：README 應整理為乾淨的使用者手冊與作品介紹（去除過期交件殘留），
    並將工程設計取捨獨立至 docs/adr/ 且由 README 連結。
    """
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "以下是交件時的原始 README" not in readme
    assert "B6 未做" not in readme
    assert "docs/adr/" in readme

    adr_dir = ROOT / "docs" / "adr"
    assert adr_dir.is_dir(), "缺少 docs/adr/ 目錄"
    assert (adr_dir / "README.md").is_file(), "缺少 docs/adr/README.md 索引"
    adr_files = sorted(p.name for p in adr_dir.glob("000*.md"))
    assert len(adr_files) >= 3, f"應至少提供 3 份核心 ADR，目前僅有: {adr_files}"
