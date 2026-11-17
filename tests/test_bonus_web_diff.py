"""加分項 B5 結果比對（CMD diff）、B1 簡單網頁介面（GET /）。"""
import http.client
import json
import threading

import pytest

from conftest import run_cli, stdout_json, write_jsonl
from actions.diff import diff_results
from actions.server import create_server


def row(mid, items, status="ok"):
    return {"meeting_id": mid, "status": status, "items": items, "warnings": [], "error": None}


def it(owner, task, due=None, priority="low"):
    return {"owner": owner, "task": task, "due": due, "priority": priority}


OLD = [row("M001", [it("甲", "寫報告", "2026-11-06", "medium"), it("乙", "訂場地")]),
       row("M002", [it(None, "網路佈線")])]
NEW = [row("M001", [it("甲", "寫報告", "2026-11-20", "medium"), it("丙", "買點心")]),
       row("M003", [it("丁", "回信")])]


# ---------- B5 diff ----------

def test_diff_by_meeting_owner_task():
    out = diff_results(OLD, NEW)
    # 甲/寫報告 只改了 due → 同一件，不算差異
    assert out == {
        "added": [{"meeting_id": "M001", "owner": "丙", "task": "買點心", "due": None, "priority": "low"},
                  {"meeting_id": "M003", "owner": "丁", "task": "回信", "due": None, "priority": "low"}],
        "removed": [{"meeting_id": "M001", "owner": "乙", "task": "訂場地", "due": None, "priority": "low"},
                    {"meeting_id": "M002", "owner": None, "task": "網路佈線", "due": None, "priority": "low"}],
    }


def test_diff_identical_is_empty():
    assert diff_results(OLD, OLD) == {"added": [], "removed": []}


def test_diff_failed_rows_have_no_items():
    old = [row("M001", [it("甲", "寫報告")])]
    new = [row("M001", [], status="failed")]
    assert diff_results(old, new)["removed"] == [{"meeting_id": "M001", "owner": "甲", "task": "寫報告",
                                                   "due": None, "priority": "low"}]


def test_cli_diff_exit_codes(tmp_path):
    a = write_jsonl(tmp_path / "a.jsonl", OLD)
    b = write_jsonl(tmp_path / "b.jsonl", NEW)
    p = run_cli("diff", a, a)
    assert p.returncode == 0 and stdout_json(p) == {"added": [], "removed": []}
    p = run_cli("diff", a, b)
    assert p.returncode == 5
    out = stdout_json(p)
    assert len(out["added"]) == 2 and len(out["removed"]) == 2


def test_cli_diff_empty_files(tmp_path):
    a = tmp_path / "a.jsonl"
    a.write_bytes(b"")
    b = write_jsonl(tmp_path / "b.jsonl", OLD)
    p = run_cli("diff", a, a)
    assert p.returncode == 0 and stdout_json(p) == {"added": [], "removed": []}
    p = run_cli("diff", a, b)
    assert p.returncode == 5 and len(stdout_json(p)["added"]) == 3


def test_cli_diff_missing_file_exit_1(tmp_path):
    a = write_jsonl(tmp_path / "a.jsonl", OLD)
    p = run_cli("diff", a, tmp_path / "nope.jsonl")
    assert p.returncode == 1 and p.stdout == b"" and p.stderr.strip() and b"Traceback" not in p.stderr


def test_cli_diff_bad_json_exit_2(tmp_path):
    a = write_jsonl(tmp_path / "a.jsonl", OLD)
    b = write_jsonl(tmp_path / "b.jsonl", ["{broken"])
    p = run_cli("diff", a, b)
    assert p.returncode == 2 and p.stdout == b"" and b"1" in p.stderr and b"Traceback" not in p.stderr


# ---------- B1 網頁介面 ----------

@pytest.fixture
def port():
    class Never:
        def complete(self, *a):
            from actions.llm import LLMError
            raise LLMError("x")
    srv = create_server("127.0.0.1", 0, Never())
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv.server_address[1]
    srv.shutdown()
    srv.server_close()


def get(port, path):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    c.request("GET", path)
    r = c.getresponse()
    body = r.read().decode("utf-8")
    c.close()
    return r.status, r.getheader("Content-Type"), body


def test_index_html(port):
    status, ct, body = get(port, "/")
    assert status == 200 and ct == "text/html; charset=utf-8"
    low = body.lower()
    assert "<textarea" in low and "<button" in low and "/extract" in body
    for col in ("owner", "task", "due", "priority", "warnings"):
        assert col in body
    # 失敗時要把錯誤代碼顯示在頁面上（errors 陣列或 error 字串都要處理）
    assert "errors" in body and ".error" in body


def test_index_with_query_string(port):
    assert get(port, "/?x=1")[0] == 200


def test_other_paths_still_json_404(port):
    status, ct, body = get(port, "/index.html")
    assert status == 404 and ct == "application/json; charset=utf-8" and json.loads(body) == {"error": "NOT_FOUND"}
