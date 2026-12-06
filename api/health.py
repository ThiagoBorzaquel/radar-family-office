import json
from http.server import BaseHTTPRequestHandler

from api.data import _health_data


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        payload, status = _health_data()
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
