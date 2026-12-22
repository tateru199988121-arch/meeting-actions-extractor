"""MA-02 測試：serve 預設 127.0.0.1、API Token、Origin/CSRF 防護、速率限制、併發上限、安全標頭與快取/日誌。"""
import http.client
import json
import threading
from contextlib import contextmanager

from conftest import good
from actions.cache import ResultCache
from actions.llm import LLMResponse
from actions.server import create_server

OK_BODY = json.dumps({
    "items": [{
        "owner": "李佳穎",
        "task": "交付切版",
        "due": "2026-11-06",
        "priority": "medium",
        "evidence": "李佳穎負責在 11/06 前交付切版",
        "due_text": "11/06 前",
    }]
}, ensure_ascii=False)


class CountingLLM:
    def __init__(self, delay_event=None, started_event=None):
        self.calls = 0
        self.lock = threading.Lock()
        self.delay_event = delay_event
        self.started_event = started_event
        self.cache_identity = "counting-llm"

    def complete(self, meeting_id, system, user):
        with self.lock:
            self.calls += 1
        if self.started_event is not None:
            self.started_event.set()
        if self.delay_event is not None:
            self.delay_event.wait(timeout=5)
        return LLMResponse(OK_BODY, input_tokens=50, output_tokens=20, model="mock")


@contextmanager
def running_server(client, **kwargs):
    srv = create_server("127.0.0.1", 0, client, **kwargs)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        yield srv.server_address[1]
    finally:
        srv.shutdown()
        srv.server_close()


def send_req(port, method, path, body=None, headers=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    payload = body.encode("utf-8") if isinstance(body, str) else body
    hdrs = {"Content-Type": "application/json"}
    if headers:
        hdrs.update(headers)
    conn.request(method, path, body=payload, headers=hdrs)
    resp = conn.getresponse()
    raw = resp.read()
    resp_headers = {k.lower(): v for k, v in resp.getheaders()}
    conn.close()
    return resp.status, resp_headers, raw


def test_cli_serve_defaults_to_loopback_and_supports_host_flag():
    """安全原則推導：serve 不可預設對外網 0.0.0.0 暴露付費 LLM 端點，
    必須預設綁定 127.0.0.1 並提供 --host 與安全／快取／日誌參數。
    """
    from actions.cli import build_parser

    parser = build_parser()
    args = parser.parse_args(["serve", "--port", "8766"])
    assert args.host == "127.0.0.1"
    assert args.no_cache is False
    assert args.log is None

    args_custom = parser.parse_args([
        "serve", "--host", "0.0.0.0", "--port", "8766", "--no-cache", "--log", "u.jsonl",
        "--api-token", "tok", "--max-concurrency", "4", "--rate-limit", "30",
    ])
    assert args_custom.host == "0.0.0.0"
    assert args_custom.no_cache is True
    assert args_custom.log == "u.jsonl"
    assert args_custom.api_token == "tok"
    assert args_custom.max_concurrency == 4
    assert args_custom.rate_limit == 30


def test_security_headers_present_on_html_json_and_error_responses():
    """安全原則推導：所有 HTTP 回應皆須包含基本防禦標頭：
    X-Content-Type-Options: nosniff、X-Frame-Options: DENY、Content-Security-Policy。
    """
    with running_server(CountingLLM()) as port:
        for path, expected_status in [("/", 200), ("/health", 200), ("/nope", 404)]:
            status, headers, _ = send_req(port, "GET", path)
            assert status == expected_status
            assert headers.get("x-content-type-options") == "nosniff"
            assert headers.get("x-frame-options") == "DENY"
            assert headers.get("content-security-policy")
            assert headers.get("referrer-policy") == "no-referrer"


def test_api_token_auth_protects_extract_but_allows_health():
    """安全原則推導：設定 api_token 後，POST /extract 必須驗證 Bearer token，
    未提供或錯誤回 401 UNAUTHORIZED；/health 維持 200 供健康檢查使用。
    """
    payload = json.dumps(good(), ensure_ascii=False)
    with running_server(CountingLLM(), api_token="s3cr3t-token") as port:
        status, _, _ = send_req(port, "GET", "/health")
        assert status == 200

        status, _, body = send_req(port, "POST", "/extract", payload)
        assert status == 401 and json.loads(body) == {"error": "UNAUTHORIZED"}

        status, _, body = send_req(port, "POST", "/extract", payload, headers={"Authorization": "Bearer wrong"})
        assert status == 401 and json.loads(body) == {"error": "UNAUTHORIZED"}

        status, _, body = send_req(port, "POST", "/extract", payload, headers={"Authorization": "Bearer s3cr3t-token"})
        assert status == 200 and json.loads(body)["status"] == "ok"


def test_cross_origin_post_extract_rejected_with_403():
    """安全原則推導：瀏覽器跨站請求會送出 Origin 標頭；
    當 Origin 與 Host 不同源且不在白名單時，POST /extract 必須回 403 FORBIDDEN_ORIGIN。
    """
    payload = json.dumps(good(), ensure_ascii=False)
    with running_server(CountingLLM(), allowed_origins=("https://trusted.example",)) as port:
        status, _, body = send_req(port, "POST", "/extract", payload, headers={"Origin": "https://evil.example"})
        assert status == 403 and json.loads(body) == {"error": "FORBIDDEN_ORIGIN"}

        status, _, _ = send_req(port, "POST", "/extract", payload, headers={"Origin": f"http://127.0.0.1:{port}"})
        assert status == 200

        status, _, _ = send_req(port, "POST", "/extract", payload, headers={"Origin": "https://trusted.example"})
        assert status == 200


def test_rate_limit_enforced_with_429():
    """安全原則推導：超過每分鐘請求上限時必須回 429 RATE_LIMIT_EXCEEDED 並附 Retry-After 標頭，
    防止付費 LLM 額度遭濫用。
    """
    payload = json.dumps(good(), ensure_ascii=False)
    with running_server(CountingLLM(), rate_limit_per_minute=2) as port:
        assert send_req(port, "POST", "/extract", payload)[0] == 200
        assert send_req(port, "POST", "/extract", payload)[0] == 200
        status, headers, body = send_req(port, "POST", "/extract", payload)
        assert status == 429
        assert json.loads(body) == {"error": "RATE_LIMIT_EXCEEDED"}
        assert "retry-after" in headers


def test_concurrency_limit_enforced_with_503():
    """安全原則推導：同時執行中的抽取請求超過 max_concurrency 上限且逾時仍無法取得名額時，
    必須回 503 SERVICE_UNAVAILABLE，保護上游 LLM 與伺服器資源。
    """
    release = threading.Event()
    started = threading.Event()
    client = CountingLLM(delay_event=release, started_event=started)
    payload = json.dumps(good(), ensure_ascii=False)

    with running_server(client, max_concurrency=1, acquire_timeout=0.05) as port:
        first_result = []

        def first_call():
            first_result.append(send_req(port, "POST", "/extract", payload)[0])

        t1 = threading.Thread(target=first_call)
        t1.start()
        assert started.wait(timeout=2.0), "第一個請求應進入 LLM 呼叫"

        status2, _, body2 = send_req(port, "POST", "/extract", payload)
        assert status2 == 503 and json.loads(body2) == {"error": "SERVICE_UNAVAILABLE"}

        release.set()
        t1.join(timeout=5.0)
        assert first_result == [200]


def test_server_integrates_cache_and_usage_log(tmp_path):
    """需求推導：serve 必須接入 ResultCache 與呼叫紀錄 on_call，
    同一筆紀錄第二次請求命中快取、不重覆呼叫 LLM，與 CLI 行為一致。
    """
    client = CountingLLM()
    cache = ResultCache(tmp_path / "cache")
    events = []
    payload = json.dumps(good(), ensure_ascii=False)

    with running_server(client, cache=cache, on_call=events.append) as port:
        status1, _, body1 = send_req(port, "POST", "/extract", payload)
        status2, _, body2 = send_req(port, "POST", "/extract", payload)
        assert status1 == 200 and status2 == 200
        assert json.loads(body1) == json.loads(body2)
        assert client.calls == 1
        assert len(events) == 1
        assert events[0]["input_tokens"] == 50 and events[0]["output_tokens"] == 20
