"""功能 4：HTTP API（介面樁，待實作）。"""
from http.server import ThreadingHTTPServer
from typing import Any


def create_server(host: str, port: int, client: Any) -> ThreadingHTTPServer:
    """建立（尚未啟動的）伺服器；client 為 LLM client。"""
    raise NotImplementedError
