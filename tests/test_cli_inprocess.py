"""In-process CLI、IO 工具與報表解析路徑測試，確保核心入口與錯誤分支具高測試覆蓋率。"""
import io
import json
import sys

import pytest

from conftest import MEETINGS, ROOT, good, write_jsonl
from actions import cli
from actions.io_utils import read_lines
from actions.llm import estimate_cost_usd
from actions.report import ReportInputError, parse_result_lines

MOCK_FILE = str(ROOT / "mock" / "mock-llm.json")


def _capture_main(monkeypatch, argv):
    buf = io.BytesIO()
    fake_stdout = type("Out", (), {"buffer": buf})()
    monkeypatch.setattr(sys, "stdout", fake_stdout)
    rc = cli.main(argv)
    return rc, buf.getvalue().decode("utf-8")


def test_inprocess_cli_validate_extract_report_diff(tmp_path, monkeypatch):
    """需求推導：in-process 呼叫 cli.main 執行完整 validate -> extract -> report -> diff 流程，
    各子指令回傳值與 stdout JSON 須與規格一致。
    """
    rc, out = _capture_main(monkeypatch, ["validate", str(MEETINGS)])
    assert rc == 2
    assert json.loads(out)["valid"] == 15

    rc_missing, _ = _capture_main(monkeypatch, ["validate", str(tmp_path / "missing.jsonl")])
    assert rc_missing == 1

    monkeypatch.setenv("ACTIONS_LLM", "mock")
    monkeypatch.setenv("ACTIONS_MOCK_FILE", MOCK_FILE)
    monkeypatch.setenv("ACTIONS_CACHE_DIR", str(tmp_path / "cache"))
    out_file = tmp_path / "result.jsonl"
    log_file = tmp_path / "usage.jsonl"

    rc_ext, ext_out = _capture_main(
        monkeypatch,
        ["extract", str(MEETINGS), "--out", str(out_file), "--log", str(log_file)],
    )
    assert rc_ext == 3
    assert json.loads(ext_out)["llm_calls"] == 19
    assert log_file.is_file()

    # 同路徑覆寫保護
    rc_same, _ = _capture_main(monkeypatch, ["extract", str(MEETINGS), "--out", str(MEETINGS)])
    assert rc_same == 2

    # 讀取不存在的輸入檔
    rc_noin, _ = _capture_main(
        monkeypatch, ["extract", str(tmp_path / "nope.jsonl"), "--out", str(tmp_path / "x.jsonl")]
    )
    assert rc_noin == 1

    # 非法 workers
    rc_w, _ = _capture_main(
        monkeypatch, ["extract", str(MEETINGS), "--out", str(tmp_path / "w.jsonl"), "--workers", "9"]
    )
    assert rc_w == 2

    # report
    rc_rep, rep_out = _capture_main(monkeypatch, ["report", str(out_file), "--today", "2026-11-16"])
    assert rc_rep == 0
    assert json.loads(rep_out)["excluded_meetings"] == 1

    rc_bad_today, _ = _capture_main(monkeypatch, ["report", str(out_file), "--today", "2026/11/16"])
    assert rc_bad_today == 2

    rc_rep_missing, _ = _capture_main(
        monkeypatch, ["report", str(tmp_path / "nope.jsonl"), "--today", "2026-11-16"]
    )
    assert rc_rep_missing == 1

    # diff（相同檔回 0，畸形檔回 2，缺檔回 1）
    rc_diff0, diff_out = _capture_main(monkeypatch, ["diff", str(out_file), str(out_file)])
    assert rc_diff0 == 0 and json.loads(diff_out) == {"added": [], "removed": []}

    rc_diff1, _ = _capture_main(monkeypatch, ["diff", str(out_file), str(tmp_path / "nope.jsonl")])
    assert rc_diff1 == 1

    bad_diff = write_jsonl(tmp_path / "bad.jsonl", [{"status": "ok", "items": []}])
    rc_diff2, _ = _capture_main(monkeypatch, ["diff", str(out_file), str(bad_diff)])
    assert rc_diff2 == 2


def test_inprocess_cli_config_error_and_serve_arg_validation(tmp_path, monkeypatch):
    """需求推導：未設定金鑰與模型時 extract/serve 回傳 4；serve 參數非法時回傳 2。"""
    for key in ("ACTIONS_LLM", "ACTIONS_MOCK_FILE", "LLM_API_KEY", "LLM_MODEL"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.chdir(tmp_path)

    rc, _ = _capture_main(monkeypatch, ["extract", str(MEETINGS), "--out", str(tmp_path / "o.jsonl")])
    assert rc == 4

    rc_srv, _ = _capture_main(monkeypatch, ["serve", "--port", "8766"])
    assert rc_srv == 4

    monkeypatch.setenv("ACTIONS_LLM", "mock")
    monkeypatch.setenv("ACTIONS_MOCK_FILE", MOCK_FILE)
    rc_bad_c, _ = _capture_main(monkeypatch, ["serve", "--port", "8766", "--max-concurrency", "0"])
    assert rc_bad_c == 2

    rc_bad_r, _ = _capture_main(monkeypatch, ["serve", "--port", "8766", "--rate-limit", "0"])
    assert rc_bad_r == 2


def test_read_lines_handles_bom_crlf_and_invalid_utf8(tmp_path):
    """需求推導：read_lines 必須剝除首行 UTF-8 BOM 與 CRLF，並將非法 UTF-8 行轉為 None 保留行號。"""
    p = tmp_path / "mixed.jsonl"
    p.write_bytes(b"\xef\xbb\xbf" + json.dumps(good(), ensure_ascii=False).encode("utf-8") + b"\r\n\xff\xfe\n")
    lines = read_lines(str(p))
    assert len(lines) == 2
    assert lines[0] is not None and not lines[0].startswith("\ufeff")
    assert lines[1] is None


def test_parse_result_lines_and_model_pricing_branches():
    """需求推導：parse_result_lines 應正確拒絕非法 UTF-8、非法結構與無效日期；
    estimate_cost_usd 應正確處理已知模型定價表與未知模型回傳 None。
    """
    with pytest.raises(ReportInputError):
        parse_result_lines([None])
    with pytest.raises(ReportInputError):
        parse_result_lines(["[1, 2]"])
    with pytest.raises(ReportInputError):
        parse_result_lines(['{"status": 123, "items": []}'])
    with pytest.raises(ReportInputError):
        parse_result_lines(['{"status": "ok", "items": "bad"}'])
    with pytest.raises(ReportInputError):
        parse_result_lines(['{"status": "ok", "items": [{"owner": "A", "due": "2026-02-30"}]}'])

    # 已知模型 claude-3-5-haiku ($0.80 / $4.00 per 1M)
    assert estimate_cost_usd("anthropic/claude-3-5-haiku-20241022", 1_000_000, 1_000_000) == 4.8
    assert estimate_cost_usd("gpt-4o-mini", 1_000_000, 0) == 0.15
    assert estimate_cost_usd("unknown-model-xyz", 100, 100) is None
    assert estimate_cost_usd("gpt-4o-mini", None, 100) is None
