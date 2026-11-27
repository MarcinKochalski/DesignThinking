import json, uuid, random
from http.server import BaseHTTPRequestHandler, HTTPServer

REPLIES = ["Hej", "Cześć"]

class H(BaseHTTPRequestHandler):
    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        self.rfile.read(n)
        if self.path == "/sessions":
            out = {"session_id": str(uuid.uuid4())}
        elif self.path.startswith("/sessions/") and self.path.endswith("/messages"):
            out = {"reply": random.choice(REPLIES)}
        else:
            self.send_response(404)
            self.end_headers()
            return
        body = json.dumps(out).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

HTTPServer(("localhost", 8000), H).serve_forever()