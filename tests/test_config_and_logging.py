"""MA-09 測試：延遲載入 dotenv、集中化設定管理與結構化日誌。"""
import io
import json
import logging
import subprocess
import sys

import pytest

from conftest import MEETINGS, ROOT, write_jsonl


def test_offline_subcommands_work_without_dotenv(tmp_path):
    """需求推導：validate/report/diff 不依賴外部 API 或 .env，
    在未安裝 python-dotenv 的環境下仍須正常運作並回傳規範結束碼，不可拋出 ModuleNotFoundError。
    """
    code = (
        "import sys; sys.modules['dotenv'] = None; "
        "from actions.cli import main; "
        "raise SystemExit(main(sys.argv[1:]))"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code, "validate", str(MEETINGS)],
        capture_output=True,
        cwd=ROOT,
        timeout=30,
    )
    assert proc.returncode == 2, proc.stderr.decode("utf-8", errors="replace")
    assert b"ModuleNotFoundError" not in proc.stderr
    summary = json.loads(proc.stdout.decode("utf-8"))
    assert summary["total"] == 28 and summary["valid"] == 15

    res_file = write_jsonl(
        tmp_path / "r.jsonl",
        [{"meeting_id": "M001", "status": "ok", "items": [], "warnings": [], "error": None}],
    )
    proc_rep = subprocess.run(
        [sys.executable, "-c", code, "report", str(res_file), "--today", "2026-11-16"],
        capture_output=True,
        cwd=ROOT,
        timeout=30,
    )
    assert proc_rep.returncode == 0
    assert b"ModuleNotFoundError" not in proc_rep.stderr

    proc_diff = subprocess.run(
        [sys.executable, "-c", code, "diff", str(res_file), str(res_file)],
        capture_output=True,
        cwd=ROOT,
        timeout=30,
    )
    assert proc_diff.returncode == 0
    assert b"ModuleNotFoundError" not in proc_diff.stderr


def test_app_config_reads_timeout_max_tokens_and_defaults():
    """需求推導：設定管理應集中於 AppConfig，提供 timeout=30.0、max_tokens=2000 等安全預設值，
    支援環境變數覆蓋，並在遇到非正數或非數值設定時明確拋出 ConfigError。
    """
    from actions.config import AppConfig
    from actions.llm import ConfigError

    default_cfg = AppConfig.from_env({})
    assert default_cfg.llm_timeout == 30.0
    assert default_cfg.llm_max_tokens == 2000
    assert default_cfg.cache_ttl_seconds == 86400
    assert default_cfg.max_concurrency == 8
    assert default_cfg.rate_limit_per_minute == 60

    custom_cfg = AppConfig.from_env({
        "LLM_TIMEOUT": "45.5",
        "LLM_MAX_TOKENS": "4096",
        "ACTIONS_CACHE_TTL": "3600",
        "ACTIONS_RETRY_BACKOFF_BASE": "0.25",
        "ACTIONS_MAX_CONCURRENCY": "4",
        "ACTIONS_RATE_LIMIT": "30",
        "LLM_INPUT_COST_PER_1M": "1.25",
        "LLM_OUTPUT_COST_PER_1M": "5.0",
    })
    assert custom_cfg.llm_timeout == 45.5
    assert custom_cfg.llm_max_tokens == 4096
    assert custom_cfg.cache_ttl_seconds == 3600
    assert custom_cfg.retry_backoff_base == 0.25
    assert custom_cfg.max_concurrency == 4
    assert custom_cfg.rate_limit_per_minute == 30
    assert custom_cfg.input_cost_per_1m == 1.25
    assert custom_cfg.output_cost_per_1m == 5.0

    for bad_env in [
        {"LLM_TIMEOUT": "0"},
        {"LLM_TIMEOUT": "-5"},
        {"LLM_TIMEOUT": "abc"},
        {"LLM_MAX_TOKENS": "0"},
        {"LLM_MAX_TOKENS": "abc"},
        {"ACTIONS_CACHE_TTL": "-1"},
    ]:
        with pytest.raises(ConfigError):
            AppConfig.from_env(bad_env)


def test_structured_logging_writes_json_to_stderr_not_stdout():
    """需求推導：結構化日誌須以標準庫 logging 寫入單行 JSON（含 timestamp/level/logger/message），
    自動清洗換行防止 log injection，且絕不寫入 stdout。
    """
    from actions.logging_utils import JsonLogFormatter

    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonLogFormatter())

    logger = logging.getLogger("actions.test_structured")
    logger.handlers = [handler]
    logger.propagate = False
    logger.setLevel(logging.INFO)

    logger.warning("retry failed\nforged_line=1", extra={"event": "llm_retry", "meeting_id": "M001"})
    output = stream.getvalue()
    lines = output.splitlines()
    assert len(lines) == 1, "單筆日誌必須嚴格為單行，防止換行注入"
    payload = json.loads(lines[0])
    assert payload["level"] == "WARNING"
    assert payload["logger"] == "actions.test_structured"
    assert payload["event"] == "llm_retry"
    assert payload["meeting_id"] == "M001"
    assert "\n" not in payload["message"]
    assert "timestamp" in payload


def test_llm_clients_use_configured_timeout_and_max_tokens(monkeypatch):
    """需求推導：build_client 必須從集中設定讀取 LLM_TIMEOUT 與 LLM_MAX_TOKENS 並傳遞給 adapter，
    不可硬編碼 30 秒與 2000 tokens。
    """
    from actions import llm as llm_mod

    captured = {}

    class FakeAnthropic:
        def __init__(self, **kwargs):
            captured["init"] = kwargs

    fake_module = type("M", (), {"Anthropic": FakeAnthropic})
    monkeypatch.setitem(sys.modules, "anthropic", fake_module)

    client = llm_mod.build_client({
        "LLM_PROVIDER": "anthropic",
        "LLM_API_KEY": "sk-test-dummy",
        "LLM_MODEL": "claude-haiku-4-5",
        "LLM_TIMEOUT": "12.5",
        "LLM_MAX_TOKENS": "1024",
    })
    assert captured["init"]["timeout"] == 12.5
    assert client.max_tokens == 1024
