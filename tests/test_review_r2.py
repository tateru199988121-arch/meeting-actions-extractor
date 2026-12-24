"""複審 R2 的紅燈測試。期望值皆由複審報告與官方單價手算，不取自程式輸出。"""
import json

from conftest import ROOT, FakeLLM, good
import re
from actions.cache import ResultCache
from actions.extract import extract_with_cache, run_extract
from actions.llm import LLMError


# ---------- R2：LLMError 參與的失敗不快取 ----------

OK_RESP = json.dumps({"items": [{"owner": "李佳穎", "task": "交付切版", "due": "2026-11-06",
                                 "priority": "medium", "evidence": "李佳穎負責在 11/06 前交付切版"}]},
                     ensure_ascii=False)


def _fast(client):
    client.retry_backoff_base = 0.0
    return client


def test_r2_auth_401_failure_not_cached(tmp_path):
    """複審 R2：401（retryable=False）失敗不得被快取；修好金鑰後第二次要真的重呼叫並成功。"""
    cache = ResultCache(tmp_path / "c")
    bad = _fast(FakeLLM([LLMError("401", retryable=False, status_code=401)]))
    rows1, calls1 = run_extract([good()], bad, cache=cache)
    assert rows1[0]["status"] == "failed" and calls1 == 1
    rows2, calls2 = run_extract([good()], _fast(FakeLLM([OK_RESP])), cache=cache)
    assert rows2[0]["status"] == "ok" and calls2 == 1


def test_r2_mixed_errors_not_cached(tmp_path):
    """複審 R2：429、429、格式錯（最後一次非 LLMError）的失敗也不得快取。"""
    cache = ResultCache(tmp_path / "c")
    mixed = _fast(FakeLLM([LLMError("429", status_code=429), LLMError("429", status_code=429), "不是 JSON"]))
    rows1, calls1 = run_extract([good()], mixed, cache=cache)
    assert rows1[0]["status"] == "failed" and calls1 == 3
    rows2, calls2 = run_extract([good()], _fast(FakeLLM([OK_RESP])), cache=cache)
    assert rows2[0]["status"] == "ok" and calls2 == 1


def test_r2_cli_format_errors_still_cached(tmp_path):
    """既有決定保留：連三次格式錯（只有 ResponseError）CLI 可快取。"""
    cache = ResultCache(tmp_path / "c")
    rows1, _ = run_extract([good()], _fast(FakeLLM(["x", "y", "z"])), cache=cache)
    assert rows1[0]["status"] == "failed"
    _, calls2 = run_extract([good()], _fast(FakeLLM([OK_RESP])), cache=cache)
    assert calls2 == 0


def test_r2_serve_never_caches_failed(tmp_path):
    """複審 R2：serve 路徑（cache_failed=False）連格式錯的 failed 也不快取。"""
    cache = ResultCache(tmp_path / "c")
    row = extract_with_cache(good(), _fast(FakeLLM(["x", "y", "z"])), cache=cache, cache_failed=False)
    assert row["status"] == "failed"
    row2 = extract_with_cache(good(), _fast(FakeLLM([OK_RESP])), cache=cache, cache_failed=False)
    assert row2["status"] == "ok"


def test_r2_server_passes_cache_failed_false():
    """serve 實際呼叫 extract_with_cache 時必須帶 cache_failed=False。"""
    source = (ROOT / "actions" / "server.py").read_text(encoding="utf-8")
    assert re.search(r"extract_with_cache\([^)]*cache_failed=False", source, re.DOTALL)


