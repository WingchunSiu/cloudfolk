"""Local protocol fixture used only in an isolated smoke sandbox."""

import json
import re
import time
from http.server import BaseHTTPRequestHandler, HTTPServer


class Reply(BaseHTTPRequestHandler):
    def do_POST(self):
        messages = json.loads(self.rfile.read(int(self.headers["Content-Length"])))[
            "messages"
        ]
        previous = " ".join(
            str(m["content"]) for m in messages[:-1] if m["role"] == "user"
        )
        marker = re.search(r"Remember the code ([a-f0-9]{12})", previous)
        answer = marker[1] if marker else "OK"
        chunk = {
            "id": "test",
            "object": "chat.completion.chunk",
            "created": int(time.time()),
            "model": "fixture",
            "choices": [
                {
                    "index": 0,
                    "delta": {"role": "assistant", "content": answer},
                    "finish_reason": None,
                }
            ],
        }
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode())
        chunk["choices"][0].update(delta={}, finish_reason="stop")
        self.wfile.write(f"data: {json.dumps(chunk)}\n\ndata: [DONE]\n\n".encode())


HTTPServer(("127.0.0.1", 18877), Reply).serve_forever()
