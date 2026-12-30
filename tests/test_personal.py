import unittest
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock
from uuid import uuid4

import httpx
from fastapi.testclient import TestClient

from cloudfolk.gateway import build
from cloudfolk.ledger import transact
from cloudfolk.sources import SourceError, google_items, page_item
from cloudfolk.watches import MAIN, check


def uid():
    return str(uuid4())


class Personal(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.now = 1_000_000
        self.wake = Mock()
        self.source = Mock()
        self.api = TestClient(
            build(
                "b" * 32,
                self.op,
                self.wake,
                google=True,
                fetch=self.source,
                web=Path("web/public"),
            )
        )
        self.auth = {"Authorization": "Bearer " + "b" * 32}

    def op(self, action, body=None):
        return transact(self.root, action, body or {}, now=self.now)

    def test_no_anonymous_access_and_invalid_sources(self):
        for path in ["memory", "sources", "watches", "inbox/read"]:
            self.assertEqual(self.api.post("/api/" + path, json={}).status_code, 401)
        for source, url in [
            ("web", "http://example.org"),
            ("web", "https://user@example.org"),
            ("gmail", "https://example.org"),
            ("sample", ""),
        ]:
            r = self.api.post(
                "/api/sources", headers=self.auth, json=dict(source=source, url=url)
            )
            self.assertIn(r.status_code, [409, 422])
        self.source.assert_not_called()

    def test_files_recall_revision_and_removal(self):
        def save(note):
            return self.api.post("/api/memory", headers=self.auth, json=note)

        n = dict(id=uid(), text="申请进度 MATS Summer 2027", pinned=False, revision=0)
        self.assertEqual(save(n).status_code, 200)
        self.assertIn(n["text"], (self.root / "memory" / (n["id"] + ".md")).read_text())
        self.assertEqual(save(n).status_code, 409)
        save(dict(n, id=uid(), text="Use Pacific time", pinned=True)).raise_for_status()

        def run(prompt):
            key = uid()
            self.op("submit", dict(id=key, thread=uid(), prompt=prompt))
            job = self.op("claim")
            self.op("complete", dict(id=key, answer="ok"))
            return job["memory"]

        self.assertEqual(run("申请结果？"), ["Use Pacific time", n["text"]])
        self.assertEqual(run("news"), ["Use Pacific time"])
        save(dict(n, text="MATS new date", revision=1)).raise_for_status()
        self.assertEqual(run("mats update"), ["Use Pacific time", "MATS new date"])
        path = "/api/memory/" + n["id"]
        self.assertEqual(
            self.api.delete(path + "?revision=1", headers=self.auth).status_code, 409
        )
        self.api.delete(path + "?revision=2", headers=self.auth).raise_for_status()
        self.assertEqual(run("mats"), ["Use Pacific time"])
        self.assertNotIn("Pacific", str(self.op("view")))
        self.assertNotIn(n["text"], (self.root / "state.json").read_text())

    def test_web_filter_failure_dedupe_and_inbox(self):
        url = "https://www.matsprogram.org/faq"
        args = dict(id=uid(), source="web", query="deadline", url=url)

        def page(day, footer):
            return page_item(
                url,
                "deadline",
                f"<script>deadline {footer}</script><p>Deadline {day}</p><footer>{footer}</footer>",
            )

        self.source.return_value = page(10, 1)
        self.api.post("/api/watches", headers=self.auth, json=args).raise_for_status()
        self.assertEqual(self.op("due"), [])
        self.now += 900
        self.assertEqual(self.op("due"), [args["id"]])
        self.source.return_value = page(10, 2)
        check(self.op, self.source, args["id"])
        self.source.side_effect = SourceError("Unavailable")
        self.assertEqual(
            check(self.op, self.source, args["id"], True)["error"], "Unavailable"
        )
        self.assertEqual(self.op("view")["jobs"], [])
        self.source.side_effect = None
        self.source.return_value = page(11, 3)
        for _ in range(2):
            check(self.op, self.source, args["id"], True)
        (event,) = self.op("view")["jobs"]
        self.assertEqual(event["thread"], MAIN)
        self.assertIn("Deadline 11", event["answer"])
        self.assertFalse(event["read"])
        self.api.post(
            "/api/inbox/read", headers=self.auth, json=[event["id"]]
        ).raise_for_status()
        self.assertTrue(self.op("view")["jobs"][0]["read"])
        self.assertNotIn("snapshot", self.op("view")["watches"][0])
        self.assertIsNone(self.op("claim"))
        self.wake.assert_not_called()

    def test_lease_expiry_and_stop_discard_late_checks(self):
        key = {"id": uid()}
        self.op("watch", dict(**key, source="gmail", query="subject:test", url=""))
        old = self.op("reserve", key)
        self.assertIsNone(self.op("reserve", key))
        self.now += 151
        new = self.op("reserve", key)
        self.assertNotEqual(old["lease"], new["lease"])
        self.assertIsNone(self.op("observe", dict(**key, lease=old["lease"], items=[])))
        self.op("unwatch", key)
        self.assertIsNone(self.op("observe", dict(**key, lease=new["lease"], items=[])))
        self.assertEqual(self.op("view")["watches"], [])

    def test_inbox_and_calendar_diffs(self):
        def item(key, version):
            return dict(id=key, version=version, title=key, detail="test")

        def play(source, *responses):
            key = uid()
            self.op("watch", dict(id=key, source=source, url="", query=""))
            for value in responses:
                check(self.op, lambda *_: value, key, manual=True)

        a, b = item("old", "old"), item("new", "new")
        play("gmail", [a], [a, b], [b], [a, b])
        c = item("review", dict(end=self.now + 300, hash="1"))
        d = item("review", dict(end=self.now + 600, hash="2"))
        play("calendar", [c], [d], [d], [])
        play("calendar", [item("past", dict(end=self.now, hash="3"))], [])
        self.assertEqual(
            [j["notification"] for j in self.op("view")["jobs"]],
            ["gmail", "calendar", "calendar"],
        )

    def test_google_read_contract(self):
        def handler(req):
            if req.url.host == "oauth2.googleapis.com":
                self.assertEqual(req.method, "POST")
                return httpx.Response(200, json={"access_token": "short"})
            self.assertEqual(req.method, "GET")
            self.assertEqual(req.headers["Authorization"], "Bearer short")
            if req.url.path.endswith("/messages"):
                self.assertEqual(req.url.params["q"], "from:test")
                data = {"messages": [{"id": "123"}]}
            elif req.url.path.endswith("/messages/123"):
                self.assertEqual(req.url.params["format"], "metadata")
                data = {
                    "payload": {"headers": [{"name": "Subject", "value": "Test"}]},
                    "snippet": "sensitive",
                }
            else:
                self.assertEqual(req.url.path, "/calendar/v3/calendars/primary/events")
                self.assertIn("timeMax", req.url.params)
                data = {
                    "timeZone": "America/Los_Angeles",
                    "items": [
                        {
                            "id": "c",
                            "summary": "Review",
                            "start": {"date": "2027-01-01"},
                            "end": {"date": "2027-01-02"},
                        }
                    ],
                }
            return httpx.Response(200, json=data)

        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            now = datetime.now(timezone.utc)
            mail = google_items(
                "gmail",
                "from:test",
                client,
                now,
                dict(client_id="id", client_secret="secret", refresh_token="refresh"),
            )
            events = google_items(
                "calendar",
                "",
                client,
                now,
                dict(client_id="id", client_secret="secret", refresh_token="refresh"),
            )
            self.assertEqual(mail[0]["title"], "Test")
            self.assertEqual(events[0]["title"], "Review")
            self.assertNotIn("sensitive", str(mail))
            self.assertNotIn("short", str(events + mail))
