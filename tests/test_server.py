"""功能 4：CMD serve --port <N>"""
import http.client
import json
import socket
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from conftest import ROOT, FakeLLM, good

from actions.server import create_server

CT = "application/json; charset=utf-8"


class KeyedFake:
    """依 meeting_id 回傳不同序列，執行緒安全。"""

    def __init__(self, table):
        self.table = {k: list(v) for k, v in table.items()}
        self.lock = threading.Lock()

    def complete(self, meeting_id, system, user):
        from actions.llm import LLMError
        with self.lock:
            seq = self.table.get(meeting_id)
            if not seq:
                raise LLMError("exhausted")
            return seq.pop(0)


OK = json.dumps({"items": [{"owner": "李佳穎", "task": "交付切版", "due": "2026-11-06", "priority": "medium",
                            "evidence": "李佳穎負責在 11/06 前交付切版", "due_text": "11/06 前"}]}, ensure_ascii=False)


@pytest.fixture
def server():
    client = KeyedFake({"M001": [OK] * 50, "M002": ["bad", "bad", "bad", OK]})
    srv = create_server("127.0.0.1", 0, client)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield srv.server_address[1]
    srv.shutdown()
    srv.server_close()


def req(port, method, path, body=None, headers=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    data = body.encode("utf-8") if isinstance(body, str) else body
    h = {"Content-Type": "application/json"}
    if headers is not None:
        h = headers
    c.request(method, path, body=data, headers=h)
    r = c.getresponse()
    raw = r.read()
    c.close()
    assert r.getheader("Content-Type") == CT
    text = raw.decode("utf-8")
    assert "\\u" not in text
    return r.status, json.loads(text)


def test_health(server):
    assert req(server, "GET", "/health") == (200, {"status": "ok"})
    assert req(server, "GET", "/health?x=1") == (200, {"status": "ok"})


def test_extract_ok_same_as_cli_row(server):
    status, body = req(server, "POST", "/extract", json.dumps(good(), ensure_ascii=False))
    assert status == 200
    assert body == {"meeting_id": "M001", "status": "ok",
                    "items": [{"owner": "李佳穎", "task": "交付切版", "due": "2026-11-06", "priority": "medium"}],
                    "warnings": [], "error": None}


def test_extract_same_id_twice_not_duplicate(server):
    for _ in range(2):
        assert req(server, "POST", "/extract", json.dumps(good(), ensure_ascii=False))[0] == 200


@pytest.mark.parametrize("body", ["", "{bad", "[1,2]", "\"str\"", "null", b"\xff\xfe"])
def test_extract_not_json_400(server, body):
    assert req(server, "POST", "/extract", body) == (400, {"errors": ["INVALID_JSON"]})


def test_extract_wrong_content_type_still_parsed(server):
    status, _ = req(server, "POST", "/extract", json.dumps(good(), ensure_ascii=False),
                    headers={"Content-Type": "text/plain"})
    assert status == 200


def test_extract_validation_422(server):
    status, body = req(server, "POST", "/extract",
                       json.dumps({"id": "m001", "date": "2026-02-30", "title": "x", "attendees": [], "notes": " "}))
    assert status == 422
    assert body == {"errors": ["TYPE_ERROR:id", "INVALID_DATE", "EMPTY_NOTES", "EMPTY_ATTENDEES"]}


def test_extract_missing_field_422(server):
    status, body = req(server, "POST", "/extract", json.dumps({"id": "M001"}))
    assert status == 422 and body["errors"][0] == "MISSING_FIELD:date"


def test_extract_llm_failed_502(server):
    status, body = req(server, "POST", "/extract", json.dumps(good(id="M002"), ensure_ascii=False))
    assert (status, body) == (502, {"error": "LLM_FAILED"})


def test_extract_unknown_mock_id_502(server):
    assert req(server, "POST", "/extract", json.dumps(good(id="M999"), ensure_ascii=False)) == (502, {"error": "LLM_FAILED"})


@pytest.mark.parametrize("method,path", [("GET", "/nope"), ("POST", "/nope"), ("GET", "/extract/x")])
def test_not_found(server, method, path):
    assert req(server, method, path, "{}" if method == "POST" else None) == (404, {"error": "NOT_FOUND"})


@pytest.mark.parametrize("method,path", [("GET", "/extract"), ("PUT", "/extract"), ("DELETE", "/health"),
                                         ("PATCH", "/extract"), ("POST", "/health")])
def test_method_not_allowed(server, method, path):
    status, body = req(server, method, path, "{}" if method in ("PUT", "PATCH", "POST") else None)
    assert (status, body) == (405, {"error": "METHOD_NOT_ALLOWED"})


@pytest.mark.parametrize("method,path,status", [("FOO", "/extract", 405), ("TRACE", "/health", 405),
                                                ("CONNECT", "/nope", 404), ("FOO", "/nope", 404)])
def test_undefined_methods_return_json(server, method, path, status):
    s_, body = req(server, method, path)
    assert s_ == status and "error" in body


@pytest.mark.parametrize("raw", [b"GARBAGE\r\n\r\n", b"GET /" + b"a" * 70000 + b" HTTP/1.1\r\n\r\n",
                                 b"GET /health HTTP/9.9\r\n\r\n"])
def test_malformed_requests_get_json_error(server, raw):
    s = socket.create_connection(("127.0.0.1", server), timeout=5)
    s.sendall(raw)
    data = b""
    while True:
        chunk = s.recv(65536)
        if not chunk:
            break
        data += chunk
    s.close()
    head, _, body = data.partition(b"\r\n\r\n")
    assert b"Content-Type: application/json; charset=utf-8" in head
    assert "error" in json.loads(body.decode("utf-8"))
    assert req(server, "GET", "/health")[0] == 200


def test_nan_body_is_400(server):
    assert req(server, "POST", "/extract", '{"id": NaN}') == (400, {"errors": ["INVALID_JSON"]})


def test_huge_body_413_and_server_survives(server):
    big = json.dumps(good(notes="字" * 800_000), ensure_ascii=False)
    assert req(server, "POST", "/extract", big) == (413, {"error": "PAYLOAD_TOO_LARGE"})
    assert req(server, "GET", "/health")[0] == 200


def test_bad_content_length_400(server):
    s = socket.create_connection(("127.0.0.1", server), timeout=5)
    s.sendall(b"POST /extract HTTP/1.1\r\nHost: x\r\nContent-Length: abc\r\n\r\n")
    data = s.recv(65536)
    s.close()
    assert data.startswith(b"HTTP/1.") and b" 400 " in data.split(b"\r\n")[0]
    assert req(server, "GET", "/health")[0] == 200


def test_concurrent_requests(server):
    body = json.dumps(good(), ensure_ascii=False)
    with ThreadPoolExecutor(max_workers=10) as ex:
        results = list(ex.map(lambda _: req(server, "POST", "/extract", body)[0], range(20)))
    assert results == [200] * 20


# ---------- CLI ----------

def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def test_cli_serve_mock(tmp_path):
    import os
    port = free_port()
    env = {k: v for k, v in os.environ.items() if not k.startswith(("LLM_", "ACTIONS_"))}
    env.update({"PYTHONPATH": str(ROOT), "ACTIONS_LLM": "mock",
                "ACTIONS_MOCK_FILE": str(ROOT / "mock" / "mock-llm.json")})
    proc = subprocess.Popen([sys.executable, "-m", "actions", "serve", "--port", str(port)],
                            cwd=tmp_path, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        for _ in range(100):
            try:
                status, body = req(port, "GET", "/health")
                break
            except (ConnectionRefusedError, OSError):
                time.sleep(0.1)
        else:
            pytest.fail("server did not start")
        assert (status, body) == (200, {"status": "ok"})
        m001 = {"id": "M001", "date": "2026-11-02", "title": "官網改版週會", "attendees": ["王小明", "李佳穎", "陳志豪"],
                "notes": "首頁橫幅確定改用新版設計。李佳穎負責在 11/06 前交付行動版切版。陳志豪下週三前整理舊頁面轉址清單。王小明會再跟法務確認隱私權條款，時間未定。"}
        status, body = req(port, "POST", "/extract", json.dumps(m001, ensure_ascii=False))
        assert status == 200 and body["status"] == "ok" and len(body["items"]) == 3
    finally:
        proc.terminate()
        out, _ = proc.communicate(timeout=10)
    assert out == b"", "stdout 只能輸出規定的 JSON；serve 不應寫 stdout"


def test_cli_serve_no_key_exit_4(tmp_path):
    from conftest import run_cli
    p = run_cli("serve", "--port", str(free_port()), cwd=tmp_path)
    assert p.returncode == 4 and p.stdout == b"" and b"Traceback" not in p.stderr


@pytest.mark.parametrize("port", ["abc", "70000", "-1"])
def test_cli_serve_bad_port(tmp_path, port):
    from conftest import run_cli
    p = run_cli("serve", "--port", port, cwd=tmp_path, env_extra={"ACTIONS_LLM": "mock"})
    assert p.returncode == 2 and p.stdout == b"" and b"Traceback" not in p.stderr


def test_short_body_times_out_with_json(server):
    s = socket.create_connection(("127.0.0.1", server), timeout=20)
    s.sendall(b"POST /extract HTTP/1.1\r\nHost: x\r\nContent-Length: 10\r\n\r\n{}")
    t0 = time.time()
    data = b""
    while True:
        chunk = s.recv(65536)
        if not chunk:
            break
        data += chunk
    s.close()
    assert time.time() - t0 < 15
    head, _, body = data.partition(b"\r\n\r\n")
    assert b" 408 " in head.split(b"\r\n")[0] and b"application/json; charset=utf-8" in head
    assert json.loads(body.decode("utf-8")) == {"error": "REQUEST_TIMEOUT"}
    assert req(server, "GET", "/health")[0] == 200
