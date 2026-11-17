"""功能 4：使用標準函式庫提供會議待辦擷取 HTTP API。"""
import json
import re
import socket
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from actions.extract import extract_record
from actions.io_utils import loads_strict
from actions.validate import validate_record
from actions.web import HTML


class _Server(ThreadingHTTPServer):
    request_queue_size = 128
    daemon_threads = True
    allow_reuse_address = True


class _Handler(BaseHTTPRequestHandler):
    timeout = 5

    def __getattr__(self, name: str) -> Any:
        if name.startswith("do_"):
            return self._dispatch
        raise AttributeError(name)

    def send_error(self, code, message=None, explain=None):
        """即使 request line 或標頭解析失敗，也回傳完整 JSON 回應。"""
        errors = {
            400: "BAD_REQUEST", 404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED",
            408: "REQUEST_TIMEOUT", 413: "PAYLOAD_TOO_LARGE", 414: "URI_TOO_LONG",
            431: "HEADERS_TOO_LARGE", 501: "METHOD_NOT_ALLOWED",
            505: "HTTP_VERSION_NOT_SUPPORTED",
        }
        error = errors.get(code, "HTTP_{}".format(code))
        if code == 501:
            code = 405
        body = json.dumps({"error": error}, ensure_ascii=False, allow_nan=False).encode("utf-8")
        # BaseHTTPRequestHandler 遇到無效 request line 時會保留 HTTP/0.9，
        # 但此時仍需送出狀態列與 Content-Type 等標頭。
        if self.request_version == "HTTP/0.9":
            self.request_version = self.protocol_version
        self.close_connection = True
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: Any) -> None:
        message = format % args
        print("{} - {}".format(self.address_string(), message.replace("\r", " ").replace("\n", " ")),
              file=sys.stderr)

    def _send_json(self, status: int, obj: Any) -> None:
        body = json.dumps(obj, ensure_ascii=False, allow_nan=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _send_html(self) -> None:
        body = HTML.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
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

    def _extract(self) -> None:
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
        row = extract_record(obj, self.server.client)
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


def create_server(host: str, port: int, client: Any) -> ThreadingHTTPServer:
    """建立（尚未啟動的）伺服器；client 為 LLM client。"""
    server = _Server((host, port), _Handler)
    server.client = client
    return server
