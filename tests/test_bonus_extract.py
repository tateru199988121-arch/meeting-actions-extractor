"""加分項 B2 結果快取、B3 並行處理、B4 呼叫紀錄（都是 extract 的選項）。"""
import json

import pytest

from conftest import MEETINGS, ROOT, run_cli, stdout_json, write_jsonl

MOCK_ENV = {"ACTIONS_LLM": "mock", "ACTIONS_MOCK_FILE": str(ROOT / "mock" / "mock-llm.json")}


def env_with_cache(tmp_path, **extra):
    env = dict(MOCK_ENV, ACTIONS_CACHE_DIR=str(tmp_path / "cache"))
    env.update(extra)
    return env


# ---------- B2 結果快取 ----------

def test_cache_second_run_no_llm_calls(tmp_path):
    env = env_with_cache(tmp_path)
    p1 = run_cli("extract", MEETINGS, "--out", tmp_path / "a.jsonl", env_extra=env)
    p2 = run_cli("extract", MEETINGS, "--out", tmp_path / "b.jsonl", env_extra=env)
    assert stdout_json(p1)["llm_calls"] == 19
    out2 = stdout_json(p2)
    # 題目：內容完全相同時第二次不呼叫 LLM → 連 failed 結果也快取（要重試請用 --no-cache）
    assert out2 == {"processed": 15, "ok": 14, "failed": 1, "skipped_invalid": 13, "llm_calls": 0}
    assert p2.returncode == 3
    assert (tmp_path / "a.jsonl").read_bytes() == (tmp_path / "b.jsonl").read_bytes()


def test_cache_all_ok_second_run_zero(tmp_path):
    rec = json.loads(MEETINGS.read_text(encoding="utf-8").splitlines()[0])
    inp = write_jsonl(tmp_path / "in.jsonl", [rec])
    env = env_with_cache(tmp_path)
    assert stdout_json(run_cli("extract", inp, "--out", tmp_path / "a.jsonl", env_extra=env))["llm_calls"] == 1
    p2 = run_cli("extract", inp, "--out", tmp_path / "b.jsonl", env_extra=env)
    assert p2.returncode == 0 and stdout_json(p2)["llm_calls"] == 0


def test_cache_miss_when_content_changes(tmp_path):
    rec = json.loads(MEETINGS.read_text(encoding="utf-8").splitlines()[0])
    mock = tmp_path / "m.json"
    good_resp = json.loads((ROOT / "mock" / "mock-llm.json").read_text(encoding="utf-8"))["M001"][0]
    mock.write_text(json.dumps({"M001": [good_resp, good_resp]}, ensure_ascii=False), encoding="utf-8")
    env = {"ACTIONS_LLM": "mock", "ACTIONS_MOCK_FILE": str(mock), "ACTIONS_CACHE_DIR": str(tmp_path / "c")}
    write_jsonl(tmp_path / "in.jsonl", [rec])
    assert stdout_json(run_cli("extract", tmp_path / "in.jsonl", "--out", tmp_path / "a.jsonl", env_extra=env))["llm_calls"] == 1
    rec2 = dict(rec, title=rec["title"] + "（改）")
    write_jsonl(tmp_path / "in.jsonl", [rec2])
    assert stdout_json(run_cli("extract", tmp_path / "in.jsonl", "--out", tmp_path / "b.jsonl", env_extra=env))["llm_calls"] == 1


def test_no_cache_flag(tmp_path):
    env = env_with_cache(tmp_path)
    run_cli("extract", MEETINGS, "--out", tmp_path / "a.jsonl", env_extra=env)
    p = run_cli("extract", MEETINGS, "--out", tmp_path / "b.jsonl", "--no-cache", env_extra=env)
    assert stdout_json(p)["llm_calls"] == 19
    # --no-cache 也不寫入快取
    env2 = env_with_cache(tmp_path / "x")
    run_cli("extract", MEETINGS, "--out", tmp_path / "c.jsonl", "--no-cache", env_extra=env2)
    p = run_cli("extract", MEETINGS, "--out", tmp_path / "d.jsonl", env_extra=env2)
    assert stdout_json(p)["llm_calls"] == 19


def test_cache_dir_unwritable_still_works(tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("x")
    env = dict(MOCK_ENV, ACTIONS_CACHE_DIR=str(blocker / "sub"))
    p = run_cli("extract", MEETINGS, "--out", tmp_path / "a.jsonl", env_extra=env)
    assert p.returncode == 3 and stdout_json(p)["ok"] == 14 and b"Traceback" not in p.stderr


# ---------- B3 並行處理 ----------

@pytest.mark.parametrize("n", [2, 4, 8])
def test_workers_same_output_as_one(tmp_path, n):
    env = env_with_cache(tmp_path)
    run_cli("extract", MEETINGS, "--out", tmp_path / "one.jsonl", "--workers", "1", "--no-cache", env_extra=env)
    p = run_cli("extract", MEETINGS, "--out", tmp_path / "n.jsonl", "--workers", str(n), "--no-cache", env_extra=env)
    assert p.returncode == 3
    assert stdout_json(p) == {"processed": 15, "ok": 14, "failed": 1, "skipped_invalid": 13, "llm_calls": 19}
    assert (tmp_path / "one.jsonl").read_bytes() == (tmp_path / "n.jsonl").read_bytes()


@pytest.mark.parametrize("n", ["0", "9", "-1", "abc"])
def test_workers_out_of_range_exit_2(tmp_path, n):
    out = tmp_path / "o.jsonl"
    p = run_cli("extract", MEETINGS, "--out", out, "--workers", n, env_extra=env_with_cache(tmp_path))
    assert p.returncode == 2 and p.stdout == b"" and not out.exists() and b"Traceback" not in p.stderr


# ---------- B4 呼叫紀錄 ----------

def read_log(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


@pytest.mark.parametrize("workers", ["1", "4"])
def test_usage_log(tmp_path, workers):
    log = tmp_path / "usage.jsonl"
    p = run_cli("extract", MEETINGS, "--out", tmp_path / "o.jsonl", "--log", log, "--workers", workers,
                "--no-cache", env_extra=env_with_cache(tmp_path))
    assert p.returncode == 3
    rows = read_log(log)
    assert len(rows) == 19
    for r in rows:
        assert {"meeting_id", "attempt", "latency_ms", "ok"} <= set(r)
        assert isinstance(r["latency_ms"], int) and r["latency_ms"] >= 0 and isinstance(r["ok"], bool)
    m017 = sorted((r["attempt"], r["ok"]) for r in rows if r["meeting_id"] == "M017")
    assert m017 == [(1, False), (2, False), (3, True)]
    m026 = sorted((r["attempt"], r["ok"]) for r in rows if r["meeting_id"] == "M026")
    assert m026 == [(1, False), (2, False), (3, False)]
    assert sorted((r["attempt"], r["ok"]) for r in rows if r["meeting_id"] == "M001") == [(1, True)]


def test_usage_log_cache_hit_writes_nothing(tmp_path):
    env = env_with_cache(tmp_path)
    run_cli("extract", MEETINGS, "--out", tmp_path / "a.jsonl", env_extra=env)
    log = tmp_path / "usage.jsonl"
    run_cli("extract", MEETINGS, "--out", tmp_path / "b.jsonl", "--log", log, env_extra=env)
    assert log.exists() and read_log(log) == []


def test_usage_log_unwritable_exit_1(tmp_path):
    p = run_cli("extract", MEETINGS, "--out", tmp_path / "o.jsonl", "--log", tmp_path / "nodir" / "u.jsonl",
                env_extra=env_with_cache(tmp_path))
    assert p.returncode == 1 and p.stdout == b"" and b"Traceback" not in p.stderr
