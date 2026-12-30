import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from uuid import uuid4

from fastapi.testclient import TestClient

from cloudfolk.activity import Recorder, live_updates
from cloudfolk.gateway import build
from cloudfolk.ledger import Conflict, transact


class TestActivity(unittest.TestCase):
    def setUp(self):
        self.updates = []
        self.agent = Recorder(lambda data: self.updates.append(json.dumps(data)))

    def feed(self, kind, **fields):
        self.agent.feed(json.dumps(dict(type=kind, toolCallId="unique", **fields)))

    def test_only_visible_text_and_bounded_tools(self):
        self.feed(
            "message_update",
            assistantMessageEvent={"type": "thinking_delta", "delta": "hidden"},
        )
        self.feed(
            "message_end",
            message={
                "role": "assistant",
                "content": [
                    {"type": "thinking", "thinking": "hidden"},
                    {"type": "text", "text": "answer"},
                ],
            },
        )
        self.assertEqual(self.agent.answer, "answer")
        self.assertFalse(self.updates)
        self.feed(
            "tool_execution_start", toolName="bash", args={"command": "echo welcome"}
        )
        self.feed(
            "tool_execution_update",
            partialResult={"content": [{"type": "text", "text": "welcome"}]},
        )
        self.feed(
            "tool_execution_end",
            isError=False,
            durationMs=9,
            result={"content": [{"type": "text", "text": "welcome"}]},
        )
        self.assertEqual("running", json.loads(self.updates[0])["actions"][0]["status"])
        self.assertEqual(
            "welcome", json.loads(self.updates[-1])["actions"][0]["output"]
        )
        for i in range(42):
            self.agent.feed(
                json.dumps(
                    dict(
                        type="tool_execution_start",
                        toolCallId=str(i),
                        toolName="read",
                        args={"path": "file"},
                    )
                )
            )
        self.assertEqual(32, len(json.loads(self.updates[-1])["actions"]))
        self.assertEqual(43, self.agent.count)

    def test_sensitive_values_and_files(self):
        self.feed("tool_execution_start", toolName="bash", args={"command": "cat .env"})
        self.feed(
            "tool_execution_end",
            isError=True,
            result={"content": [{"type": "text", "text": "sensitive"}]},
        )
        self.feed(
            "workspace_files",
            files=[
                {"path": "report.md", "content": "# Report"},
                {"path": "credentials.txt", "content": "sensitive"},
                {"path": "../outside.txt", "content": "sensitive"},
                {"path": "keys.txt", "content": "API_KEY=sensitive"},
            ],
        )
        self.assertNotIn("sensitive", "".join(self.updates))
        self.assertEqual("# Report", self.agent.files["report.md"]["content"])
        self.assertNotIn("../outside.txt", self.agent.files)

    def test_progress_coalesces_while_writer_is_busy(self):
        started, release = Event(), Event()
        writes = []

        def save(value):
            started.set()
            release.wait(2)
            writes.append(value["step"])

        event = {"step": 1}
        with live_updates(save) as push:
            push(event)
            self.assertTrue(started.wait(2))
            for i in [2, 3, 4]:
                event["step"] = i
                push(event)
            release.set()
        self.assertEqual([1, 4], writes)

    def test_private_snapshot_and_stale_worker(self):
        with TemporaryDirectory() as root:

            def change(op, body):
                return transact(Path(root), op, body)

            api = TestClient(
                build("a" * 32, change, lambda: None, web=Path("web/public"))
            )
            auth = {"Authorization": "Bearer " + "a" * 32}
            job = str(uuid4())
            change("submit", dict(id=job, thread=job, prompt="demo"))
            change("claim", {})
            self.feed(
                "tool_execution_start", toolName="bash", args={"command": "echo hello"}
            )
            trace = json.loads(self.updates[0])
            change("progress", dict(id=job, trace=trace))
            url = "/api/activity/" + job
            self.assertEqual(401, api.get(url).status_code)
            self.assertEqual(trace, api.get(url, headers=auth).json())
            state = api.get("/api/state", headers=auth).json()
            self.assertEqual(1, state["jobs"][0]["actionCount"])
            self.assertNotIn("echo hello", json.dumps(state))
            change("complete", dict(id=job, answer="done"))
            with self.assertRaises(Conflict):
                change("progress", dict(id=job, trace={}))
            self.assertEqual(trace, api.get(url, headers=auth).json())
