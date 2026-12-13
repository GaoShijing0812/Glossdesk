"""Local mock of a MaaS OpenAI-compatible endpoint for OFFLINE testing.

Run:  python scripts/mock_maas.py            -> listens on http://127.0.0.1:9009/v1
Used by scripts/test_maas.py --mock to validate the MaaS client without real credentials.
"""
from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, HTTPServer

PORT = 9009


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # silence
        return

    def do_POST(self):
        if not self.path.endswith("/chat/completions"):
            self.send_response(404)
            self.end_headers()
            return
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length)
        try:
            data = json.loads(body)
            user = [m for m in data.get("messages", []) if m.get("role") == "user"][0]["content"]
            lines = json.loads(user).get("lines", [])
        except Exception:
            lines = []
        translated = ["【M译】" + str(x) for x in lines]
        content = json.dumps(translated, ensure_ascii=False)
        payload = json.dumps({"choices": [{"message": {"role": "assistant", "content": content}}]},
                             ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


def serve(port: int = PORT):
    httpd = HTTPServer(("127.0.0.1", port), _Handler)
    httpd.serve_forever()


if __name__ == "__main__":
    serve()
