from __future__ import annotations

import hmac
import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def start_server(engine, port=18791):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def allowed_origin(self):
            origin = self.headers.get("Origin", "")
            return not origin or bool(re.fullmatch(r"chrome-extension://[a-p]{32}", origin))

        def reply(self, status, data):
            encoded = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            origin = self.headers.get("Origin")
            if origin and self.allowed_origin():
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Vary", "Origin")
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(encoded)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(encoded)

        def do_OPTIONS(self):
            if not self.allowed_origin():
                return self.reply(403, {"error": "不允许的来源"})
            self.send_response(204)
            origin = self.headers.get("Origin")
            if origin:
                self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
            self.end_headers()

        def do_POST(self):
            if (self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}"
                    or not self.allowed_origin()
                    or not hmac.compare_digest(self.headers.get("Authorization", ""), "Bearer " + engine.token)):
                return self.reply(403, {"error": "连接码不正确，或请求来源不允许"})
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 58 * 1024 * 1024:
                    return self.reply(413, {"error": "请求过大或为空"})
                self.connection.settimeout(30)
                data = json.loads(self.rfile.read(size))
                if not isinstance(data, dict):
                    raise ValueError("请求必须为对象")
                result = engine.dispatch(self.path, data)
                return self.reply(200, result)
            except (ValueError, KeyError, TypeError, OSError) as exc:
                return self.reply(400, {"error": str(exc)})

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server
