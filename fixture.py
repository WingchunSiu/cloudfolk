"""Scripted OpenAI protocol fixture for isolated Pi integration tests."""

import os
import json
import re
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

STEPS = {
    "Workspace roundtrip": [
        ("workspace_write", {"path": "proof.md", "content": "first"}),
        (
            "workspace_edit",
            {"path": "proof.md", "oldText": "first", "newText": "second"},
        ),
        ("workspace_ls", {}),
        ("workspace_read", {"path": "proof.md"}),
    ],
    "Shell roundtrip": [
        (
            "sandbox_bash",
            {
                "command": 'set -e; test -z "$CLOUDFOLK_API_KEY"; test "$(cat proof.md)" = second; printf third > proof.md; show-file proof.md'
            },
        ),
        ("workspace_read", {"path": "proof.md"}),
    ],
    "Paused edit": [
        (
            "workspace_edit",
            {"path": "proof.md", "oldText": "third", "newText": "fourth"},
        ),
        ("workspace_read", {"path": "proof.md"}),
    ],
    "Resume shell": [("sandbox_bash", {"command": "cat proof.md"})],
    "List watches": [("cloudfolk", {"action": "list_watches"})],
}


class Reply(BaseHTTPRequestHandler):
    def do_POST(self):
        if token := os.getenv("FIXTURE_TOKEN"):
            if self.headers.get("Authorization") != "Bearer " + token:
                self.send_error(401)
                return
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        messages = request["messages"]
        last = max(i for i, m in enumerate(messages) if m["role"] == "user")
        prompt = str(messages[last]["content"])
        previous = " ".join(
            str(m["content"]) for m in messages[:last] if m["role"] == "user"
        )
        marker = re.search(r"Remember the code ([a-f0-9]{12})", previous)
        answer = marker[1] if marker else "OK"
        plan = next((steps for name, steps in STEPS.items() if name in prompt), [])
        results = [m for m in messages[last + 1 :] if m["role"] == "tool"]
        names = [t["function"]["name"] for t in request.get("tools", [])]
        delta = {"role": "assistant"}
        if set(names) & {
            "read",
            "write",
            "edit",
            "bash",
            "grep",
            "ls",
            "find",
            "codemode",
        }:
            delta["content"] = "Unexpected local tools: " + str(names)
        elif len(results) < len(plan):
            tool, args = plan[len(results)]
            if tool not in names:
                delta["content"] = "Missing tool: " + str(names)
            else:
                delta["tool_calls"] = [
                    dict(
                        index=0,
                        id=f"call_{last}_{len(results)}",
                        type="function",
                        function=dict(name=tool, arguments=json.dumps(args)),
                    )
                ]
        else:
            delta["content"] = str(results[-1]["content"]) if results else answer
        chunk = {
            "id": "test",
            "object": "chat.completion.chunk",
            "created": int(time.time()),
            "model": "fixture",
            "choices": [{"index": 0, "delta": delta, "finish_reason": None}],
        }
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode())
        chunk["choices"][0].update(
            delta={}, finish_reason="tool_calls" if "tool_calls" in delta else "stop"
        )
        self.wfile.write(f"data: {json.dumps(chunk)}\n\ndata: [DONE]\n\n".encode())


if __name__ == "__main__":
    HTTPServer(("127.0.0.1", 18877), Reply).serve_forever()
