"""Bounded activity snapshots. Never persist raw Pi messages or thinking events."""

import base64
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from copy import deepcopy
from uuid import UUID
from urllib.parse import urlsplit

SECRET = re.compile(
    r"(?i)\b(?:authorization|password|api[_-]?key|[\w-]*(?:token|secret)|cookie|bearer|private key)\b|(?:sk-|wk-|ws-|ghp_|github_pat_|AIza)[a-zA-Z0-9_-]{8,}|[A-Za-z0-9_+/=-]{60,}"
)
SENSITIVE = re.compile(
    r"(?i)(?:\.env\b|credentials|\.ssh/|/proc/|\.pem\b|\b(?:printenv|env|set|export)\b|\.cloudfolk/|/sessions/)"
)


def clean(value, limit=2200):
    s = re.sub(r"/__modal/volumes/vo-[A-Za-z0-9_-]+", "/home/agent", str(value))
    if SECRET.search(s):
        return "[Sensitive content hidden]"
    s = re.sub(r"\x1b\[[0-9;]*[a-zA-Z]|[\x00-\x08\x0b-\x1f]", "", s)
    return s[:limit] + ("…" if len(s) > limit else "")


def text(parts):
    return "\n".join(
        p["text"]
        for p in parts
        if isinstance(p, dict)
        and p.get("type") == "text"
        and isinstance(p.get("text"), str)
    )


@contextmanager
def live_updates(save):
    """Drain Pi continuously. At most one commit in flight and one pending snapshot."""
    with ThreadPoolExecutor(max_workers=1) as worker:
        latest = None

        def publish(trace):
            nonlocal latest
            if latest:
                latest.cancel()  # skip only queued, superseded snapshots
            latest = worker.submit(save, deepcopy(trace))

        yield publish
        if latest:
            latest.result()


class Recorder:
    def __init__(self, publish):
        self.publish = publish
        self.calls = {}
        self.files = {}
        self.count = 0
        self.frame = None
        self.previous = []
        self.last = 0
        self.answer = ""
        self.error = ""

    def push(self, partial=False):
        now = time.monotonic()
        if not self.publish or (partial and now - self.last < 0.75):
            return
        self.last = now
        self.publish(
            dict(
                count=self.count,
                actions=[v[0] for v in self.calls.values()],
                files=list(self.files.values()),
                frame=self.frame,
                previous=self.previous,
            )
        )

    def shell_output(self, output):
        for action, hidden in reversed(self.calls.values()):
            if (
                action["tool"] == "bash"
                and action["status"] == "running"
                and not hidden
            ):
                action["output"] = clean(output)
                self.push(True)
                break

    def feed(self, line):
        event = json.loads(line)
        kind = event.get("type")
        if kind == "message_end":
            m = event["message"]
            if m.get("role") == "assistant":
                self.error = (
                    m.get("errorMessage", "")
                    if m.get("stopReason") in ("error", "aborted")
                    else ""
                )
                self.answer = (
                    text(m.get("content", []))
                    if m.get("stopReason") != "toolUse"
                    else ""
                )
            return
        if kind == "workspace_files":
            previous = self.files
            self.files = {}
            budget = 540000
            for file in [*event["files"][:8], *previous.values()]:
                path = file["path"]
                if len(self.files) >= 8 or path in self.files:
                    continue
                if (
                    not re.fullmatch(
                        r"[^./\\][^/\\]{0,200}\.(?:txt|csv|md|png)", path, re.I
                    )
                    or SENSITIVE.search(path)
                    or SECRET.search(path)
                ):
                    continue
                if path.lower().endswith(".png"):
                    data = file.get("png", "")
                    if len(data) > budget or not data.startswith("iVBORw0KGgo"):
                        continue
                    base64.b64decode(data, validate=True)
                    budget -= len(data)
                    self.files[path] = dict(path=path, png=data)
                else:
                    self.files[path] = dict(
                        path=path, content=clean(file["content"], 12000)
                    )
            self.push()
            return
        if kind == "display_frame":
            image = event["image"]
            if len(image) <= 450000 and image.startswith("/9j/"):
                base64.b64decode(image, validate=True)
                if self.frame and image != self.frame:
                    self.previous = (self.previous + [self.frame])[-2:]
                self.frame = image
                self.push()
            return
        if kind not in (
            "tool_execution_start",
            "tool_execution_update",
            "tool_execution_end",
        ):
            return
        key = event["toolCallId"]
        if kind == "tool_execution_start":
            args = event.get("args") or {}
            name = (
                (event.get("toolName") or "")
                .removeprefix("workspace_")
                .removeprefix("sandbox_")
            )
            tool = (
                name
                if name in ("bash", "read", "write", "edit", "grep", "find", "ls")
                else "tool"
            )
            detail = str(args.get("command" if tool == "bash" else "path", ""))
            if name == "cloudfolk":
                tool = "Cloudfolk"
                detail = {
                    "watch_replies": "Watch Gmail replies",
                    "watch_calendar": "Watch Calendar",
                    "watch_web": "Watch web page",
                    "watch_gmail": "Watch Gmail",
                    "gmail_search": "Search Gmail",
                    "calendar_list": "Read Calendar",
                    "remember": "Save memory",
                    "stop_watch": "Stop watch",
                    "list_watches": "List watches",
                }.get(args.get("action"), "Personal task")
            elif name == "mcp__parallel__web_search":
                tool = "web_search"
                detail = "Parallel"
            elif name == "mcp__parallel__web_fetch":
                tool = "web_fetch"
                domains = []
                for url in args.get("urls") or []:
                    try:
                        host = urlsplit(str(url)).hostname
                    except ValueError:
                        continue
                    if host:
                        domains.append(host)
                detail = ", ".join(dict.fromkeys(domains)) or "Parallel"
            detail = re.sub(
                r"/__modal/volumes/vo-[A-Za-z0-9_-]+", "/home/agent", detail
            )
            hidden = bool(SENSITIVE.search(detail) or SECRET.search(detail))
            self.count += 1
            action = dict(
                id=self.count,
                tool=tool,
                detail="[Sensitive command hidden]" if hidden else clean(detail, 480),
                status="running",
                started=int(time.time()),
            )
            self.calls[key] = (action, hidden)
            if len(self.calls) > 32:
                self.calls.pop(next(iter(self.calls)))
            self.push()
            return
        if key not in self.calls:
            return
        action, hidden = self.calls[key]
        partial = kind == "tool_execution_update"
        result = event.get("partialResult" if partial else "result") or {}
        if action["tool"] == "bash" and not hidden:
            out = text(result.get("content", []))
            if out:
                action["output"] = clean(out)
        if not partial:
            action["status"] = "error" if event.get("isError") else "done"
            if isinstance(event.get("durationMs"), (int, float)):
                action["ms"] = max(0, int(event["durationMs"]))
        self.push(partial)


def trace_path(root, key):
    return root / "activity" / (str(UUID(key)) + ".json")
