"""功能 4：使用標準函式庫提供具安全防護、快取與呼叫紀錄的會議待辦擷取 HTTP API。"""
import hmac
import json
import math
import re
import socket
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable, Deque, Dict, FrozenSet, Iterable, Optional, Tuple
from urllib.parse import urlsplit

from actions.cache import ResultCache
from actions.extract import extract_with_cache
from actions.io_utils import loads_strict
from actions.logging_utils import get_logger
from actions.validate import validate_record
from actions.web import HTML

_LOGGER = get_logger("actions.server")

_CSP_JSON = "default-src 'none'; frame-ancestors 'none'"
_CSP_HTML = (
    "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
    "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
)


class _RateLimiter:
    """以滑動時間窗依來源 IP 執行速率限制。"""

    def __init__(
        self,
        max_requests: int,
        window_seconds: float = 60.0,
        time_fn: Callable[[], float] = time.monotonic,
    ) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._time_fn = time_fn
        self._lock = threading.Lock()
        self._buckets: Dict[str, Deque[float]] = {}

    def allow(self, client_key: str) -> Tuple[bool, int]:
        now = self._time_fn()
        cutoff = now - self.window_seconds
        with self._lock:
            bucket = self._buckets.get(client_key)
            if bucket is None:
                bucket = deque()
                self._buckets[client_key] = bucket
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= self.max_requests:
                retry_after = max(1, int(math.ceil(bucket[0] + self.window_seconds - now)))
                return False, retry_after
            bucket.append(now)
            return True, 0


class _Server(ThreadingHTTPServer):
    request_queue_size = 128
    daemon_threads = True
    allow_reuse_address = True

    client: Any
    api_token: Optional[str]
    allowed_origins: FrozenSet[str]
    rate_limiter: Optional[_RateLimiter]
    concurrency_sem: threading.BoundedSemaphore
    acquire_timeout: float
    cache: Optional[ResultCache]
    on_call: Optional[Callable[[Dict[str, Any]], None]]
    on_call_lock: threading.Lock


class _Handler(BaseHTTPRequestHandler):
    timeout = 5

    def _app_server(self) -> _Server:
        assert isinstance(self.server, _Server)
        return self.server

    def __getattr__(self, name: str) -> Any:
        if name.startswith("do_"):
            return self._dispatch
        raise AttributeError(name)

    def _send_security_headers(self, *, is_html: bool = False) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", _CSP_HTML if is_html else _CSP_JSON)

    def send_error(self, code: int, message: Optional[str] = None, explain: Optional[str] = None) -> None:
        """即使 request line 或標頭解析失敗，也回傳完整 JSON 回應與安全標頭。"""
        errors = {
            400: "BAD_REQUEST",
            401: "UNAUTHORIZED",
            403: "FORBIDDEN_ORIGIN",
            404: "NOT_FOUND",
            405: "METHOD_NOT_ALLOWED",
            408: "REQUEST_TIMEOUT",
            413: "PAYLOAD_TOO_LARGE",
            414: "URI_TOO_LONG",
            429: "RATE_LIMIT_EXCEEDED",
            431: "HEADERS_TOO_LARGE",
            501: "METHOD_NOT_ALLOWED",
            503: "SERVICE_UNAVAILABLE",
            505: "HTTP_VERSION_NOT_SUPPORTED",
        }
        error = errors.get(code, "HTTP_{}".format(code))
        if code == 501:
            code = 405
        body = json.dumps({"error": error}, ensure_ascii=False, allow_nan=False).encode("utf-8")
        if self.request_version == "HTTP/0.9":
            self.request_version = self.protocol_version
        self.close_connection = True
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self._send_security_headers(is_html=False)
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: Any) -> None:
        message = format % args
        _LOGGER.info(
            "%s - %s",
            self.address_string(),
            message,
            extra={"event": "http_access", "client": self.address_string()},
        )

    def _send_json(
        self,
        status: int,
        obj: Any,
        *,
        extra_headers: Optional[Dict[str, str]] = None,
    ) -> None:
        body = json.dumps(obj, ensure_ascii=False, allow_nan=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self._send_security_headers(is_html=False)
        if extra_headers:
            for key, value in extra_headers.items():
                self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _send_html(self) -> None:
        body = HTML.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self._send_security_headers(is_html=True)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _discard_body(self, length: int) -> None:
        """分塊丟棄超大 body，讓正在傳送的 client 可正常收到 413。"""
        previous_timeout = self.connection.gettimeout()
        self.connection.settimeout(1)
        try:
            while length:
                chunk = self.rfile.read(min(length, 65536))
                if not chunk:
                    break
                length -= len(chunk)
        except OSError:
            pass
        finally:
            self.connection.settimeout(previous_timeout)

    def _is_origin_allowed(self) -> bool:
        origin = self.headers.get("Origin")
        if origin is None:
            return True
        if origin in self._app_server().allowed_origins:
            return True
        parsed = urlsplit(origin)
        host = self.headers.get("Host")
        if not host or parsed.scheme not in ("http", "https") or not parsed.netloc:
            return False
        return parsed.netloc.lower() == host.lower()

    def _is_authorized(self) -> bool:
        expected = self._app_server().api_token
        if not expected:
            return True
        auth = self.headers.get("Authorization", "")
        if not auth.startswith("Bearer "):
            return False
        provided = auth[7:]
        return hmac.compare_digest(provided, expected)

    def _emit_call_event(self, event: Dict[str, Any]) -> None:
        app_server = self._app_server()
        callback = app_server.on_call
        if callback is not None:
            with app_server.on_call_lock:
                callback(event)

    def _extract(self) -> None:
        app_server = self._app_server()
        if not self._is_origin_allowed():
            self._send_json(403, {"error": "FORBIDDEN_ORIGIN"})
            return
        if not self._is_authorized():
            self._send_json(
                401,
                {"error": "UNAUTHORIZED"},
                extra_headers={"WWW-Authenticate": "Bearer"},
            )
            return
        if app_server.rate_limiter is not None:
            allowed, retry_after = app_server.rate_limiter.allow(self.address_string())
            if not allowed:
                self._send_json(
                    429,
                    {"error": "RATE_LIMIT_EXCEEDED"},
                    extra_headers={"Retry-After": str(retry_after)},
                )
                return

        raw_length = self.headers.get("Content-Length", "0")
        try:
            if re.fullmatch(r"[0-9]+", raw_length) is None:
                raise ValueError("invalid Content-Length")
            length = int(raw_length)
        except ValueError:
            self.close_connection = True
            self._send_json(400, {"errors": ["INVALID_JSON"]})
            return
        if length > 1_048_576:
            self.close_connection = True
            self._send_json(413, {"error": "PAYLOAD_TOO_LARGE"})
            self._discard_body(length)
            return
        try:
            body = self.rfile.read(length)
        except (socket.timeout, TimeoutError):
            self.close_connection = True
            self._send_json(408, {"error": "REQUEST_TIMEOUT"})
            return
        if len(body) < length:
            self.close_connection = True
            self._send_json(408, {"error": "REQUEST_TIMEOUT"})
            return
        try:
            obj = loads_strict(body.decode("utf-8"))
        except (UnicodeError, ValueError, RecursionError):
            self._send_json(400, {"errors": ["INVALID_JSON"]})
            return
        if not isinstance(obj, dict):
            self._send_json(400, {"errors": ["INVALID_JSON"]})
            return
        errors = validate_record(obj)
        if errors:
            self._send_json(422, {"errors": errors})
            return

        acquired = app_server.concurrency_sem.acquire(timeout=app_server.acquire_timeout)
        if not acquired:
            self._send_json(503, {"error": "SERVICE_UNAVAILABLE"})
            return
        try:
            on_call = self._emit_call_event if app_server.on_call is not None else None
            row = extract_with_cache(
                obj,
                app_server.client,
                cache=app_server.cache,
                on_call=on_call,
                cache_failed=False,
            )
        finally:
            app_server.concurrency_sem.release()

        if row["status"] == "failed":
            self._send_json(502, {"error": "LLM_FAILED"})
        else:
            self._send_json(200, row)

    def _dispatch(self) -> None:
        try:
            path = self.path.split("?", 1)[0]
            method = "GET" if self.command == "HEAD" else self.command
            if path == "/":
                if method == "GET":
                    self._send_html()
                else:
                    self._send_json(405, {"error": "METHOD_NOT_ALLOWED"})
            elif path == "/health":
                if method == "GET":
                    self._send_json(200, {"status": "ok"})
                else:
                    self._send_json(405, {"error": "METHOD_NOT_ALLOWED"})
            elif path == "/extract":
                if method == "POST":
                    self._extract()
                else:
                    self._send_json(405, {"error": "METHOD_NOT_ALLOWED"})
            else:
                self._send_json(404, {"error": "NOT_FOUND"})
        except Exception as exc:
            self.close_connection = True
            self.log_error("unexpected error: %s", exc)
            self._send_json(500, {"error": "INTERNAL_ERROR"})

    do_GET = _dispatch
    do_POST = _dispatch
    do_PUT = _dispatch
    do_DELETE = _dispatch
    do_PATCH = _dispatch
    do_HEAD = _dispatch
    do_OPTIONS = _dispatch


def create_server(
    host: str,
    port: int,
    client: Any,
    *,
    api_token: Optional[str] = None,
    rate_limit_per_minute: Optional[int] = 60,
    max_concurrency: int = 8,
    acquire_timeout: float = 5.0,
    allowed_origins: Iterable[str] = (),
    cache: Optional[ResultCache] = None,
    on_call: Optional[Callable[[Dict[str, Any]], None]] = None,
) -> ThreadingHTTPServer:
    """建立（尚未啟動的）伺服器；支援可選 Token 驗證、Origin 檢查、限流、併發上限、快取與呼叫紀錄。"""
    if max_concurrency < 1:
        raise ValueError("max_concurrency must be at least 1")
    if rate_limit_per_minute is not None and rate_limit_per_minute < 1:
        raise ValueError("rate_limit_per_minute must be at least 1")
    server = _Server((host, port), _Handler)
    server.client = client
    server.api_token = api_token or None
    server.allowed_origins = frozenset(origin.strip() for origin in allowed_origins if origin.strip())
    server.rate_limiter = (
        _RateLimiter(rate_limit_per_minute) if rate_limit_per_minute is not None else None
    )
    server.concurrency_sem = threading.BoundedSemaphore(max_concurrency)
    server.acquire_timeout = acquire_timeout
    server.cache = cache
    server.on_call = on_call
    server.on_call_lock = threading.Lock()
    return server
