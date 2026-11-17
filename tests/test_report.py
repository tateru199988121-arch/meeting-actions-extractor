"""功能 3：CMD report <result.jsonl> --today YYYY-MM-DD"""
import json
from datetime import date

import pytest

from conftest import run_cli, stdout_json, write_jsonl
from actions.report import build_report

TODAY = date(2026, 11, 16)


def row(mid, items, status="ok"):
    return {"meeting_id": mid, "status": status, "items": items if status == "ok" else [],
            "warnings": [], "error": None if status == "ok" else "LLM_FAILED"}


def it(owner, due, task="t"):
    return {"owner": owner, "task": task, "due": due, "priority": "medium" if due else "low"}


def test_counts_and_boundaries():
    rows = [row("M001", [it("甲", "2026-11-15"),   # overdue
                         it("甲", "2026-11-16"),   # == today → within
                         it("甲", "2026-11-23"),   # today+7 → within
                         it("甲", "2026-11-24"),   # today+8 → 都不算
                         it("甲", None)])]
    assert build_report(rows, TODAY) == {"today": "2026-11-16", "excluded_meetings": 0, "owners": [
        {"owner": "甲", "total": 5, "overdue": 1, "due_within_7_days": 2, "no_due": 1}]}


def test_failed_excluded_and_unassigned_last():
    rows = [row("M001", [it(None, "2026-11-01"), it(None, "2026-11-02"), it("乙", None)]),
            row("M002", [], status="failed"),
            row("M003", [], status="failed")]
    out = build_report(rows, TODAY)
    assert out["excluded_meetings"] == 2
    assert [o["owner"] for o in out["owners"]] == ["乙", "(未指派)"]
    assert out["owners"][1] == {"owner": "(未指派)", "total": 2, "overdue": 2, "due_within_7_days": 0, "no_due": 0}


def test_sorting_overdue_total_codepoint():
    rows = [row("M001", [it("王", None), it("王", None), it("王", None),
                         it("李", "2026-11-01"),
                         it("陳", "2026-11-01"), it("陳", None),
                         it("B", "2026-11-01"), it("A", "2026-11-01")])]
    owners = [o["owner"] for o in build_report(rows, TODAY)["owners"]]
    # overdue 遞減：陳(1, total 2) 先；A、B、李 同為 (1, 1) 依碼位 A < B < 李；王 overdue 0 最後
    assert owners == ["陳", "A", "B", "李", "王"]


def test_all_failed_and_empty():
    assert build_report([row("M001", [], "failed")], TODAY) == {"today": "2026-11-16", "excluded_meetings": 1, "owners": []}
    assert build_report([], TODAY) == {"today": "2026-11-16", "excluded_meetings": 0, "owners": []}


# ---------- CLI ----------

def test_cli_ok(tmp_path):
    f = write_jsonl(tmp_path / "r.jsonl", [row("M001", [it("李佳穎", "2026-11-06"), it("李佳穎", "2026-11-20")]),
                                           row("M002", [], "failed")])
    p = run_cli("report", f, "--today", "2026-11-16")
    assert p.returncode == 0
    assert stdout_json(p) == {"today": "2026-11-16", "excluded_meetings": 1, "owners": [
        {"owner": "李佳穎", "total": 2, "overdue": 1, "due_within_7_days": 1, "no_due": 0}]}


def test_cli_empty_file(tmp_path):
    f = tmp_path / "r.jsonl"
    f.write_bytes(b"")
    p = run_cli("report", f, "--today", "2026-11-16")
    assert p.returncode == 0
    assert stdout_json(p) == {"today": "2026-11-16", "excluded_meetings": 0, "owners": []}


def test_cli_blank_lines_ok(tmp_path):
    f = tmp_path / "r.jsonl"
    f.write_text("\n" + json.dumps(row("M001", [it("甲", None)]), ensure_ascii=False) + "\n\n", encoding="utf-8")
    p = run_cli("report", f, "--today", "2026-11-16")
    assert p.returncode == 0 and stdout_json(p)["owners"][0]["no_due"] == 1


def test_cli_missing_file_exit_1(tmp_path):
    p = run_cli("report", tmp_path / "nope.jsonl", "--today", "2026-11-16")
    assert p.returncode == 1 and p.stdout == b"" and p.stderr.strip() and b"Traceback" not in p.stderr


@pytest.mark.parametrize("today", ["2026/11/16", "2026-02-30", "20261116", "", "2026-11-16x"])
def test_cli_bad_today_exit_2(tmp_path, today):
    f = write_jsonl(tmp_path / "r.jsonl", [row("M001", [])])
    p = run_cli("report", f, "--today", today)
    assert p.returncode == 2 and p.stdout == b"" and p.stderr.strip() and b"Traceback" not in p.stderr


def test_cli_bad_json_line_exit_2_reports_line(tmp_path):
    f = write_jsonl(tmp_path / "r.jsonl", [row("M001", []), "", "{broken"])
    p = run_cli("report", f, "--today", "2026-11-16")
    assert p.returncode == 2 and p.stdout == b""
    assert b"3" in p.stderr and b"Traceback" not in p.stderr


@pytest.mark.parametrize("bad", ['{"meeting_id": "M001", "status": "ok", "items": [], "x": NaN}', "[1,2]", json.dumps({"meeting_id": "M001", "status": "ok", "items": "x"}),
                                 json.dumps({"meeting_id": "M001", "status": "ok", "items": [{"owner": "甲", "due": "11/06"}]})])
def test_cli_bad_structure_exit_2(tmp_path, bad):
    f = write_jsonl(tmp_path / "r.jsonl", [bad])
    p = run_cli("report", f, "--today", "2026-11-16")
    assert p.returncode == 2 and p.stdout == b"" and b"1" in p.stderr and b"Traceback" not in p.stderr


def test_cli_end_to_end_with_extract(tmp_path):
    from conftest import MEETINGS, ROOT
    out = tmp_path / "result.jsonl"
    env = {"ACTIONS_LLM": "mock", "ACTIONS_MOCK_FILE": str(ROOT / "mock" / "mock-llm.json")}
    assert run_cli("extract", MEETINGS, "--out", out, env_extra=env).returncode == 3
    p = run_cli("report", out, "--today", "2026-11-16")
    assert p.returncode == 0
    rep = stdout_json(p)
    assert rep["excluded_meetings"] == 1
    assert rep["owners"][-1]["owner"] == "(未指派)"
    owners = rep["owners"][:-1]
    keys = [(-o["overdue"], -o["total"], o["owner"]) for o in owners]
    assert keys == sorted(keys)
    assert sum(o["total"] for o in rep["owners"]) == 32
