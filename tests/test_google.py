"""Offline OAuth, Pi tool authorization and thread notification tests."""

import os
import unittest
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import httpx
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from cloudfolk.gateway import build
from cloudfolk.google_link import SCOPES
from cloudfolk.ledger import transact
from cloudfolk.personal import PersonalTools
from cloudfolk.sources import google_items
from cloudfolk.watches import check


def uid():
    return str(uuid4())


def reply(data):
    return httpx.Response(
        200, json=data, request=httpx.Request("POST", "https://example.org")
    )


class Google(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        env = patch.dict(
            os.environ,
            CF_GOOGLE_KEY=Fernet.generate_key().decode(),
            GOOGLE_CLIENT_ID="test.apps.googleusercontent.com",
            GOOGLE_CLIENT_SECRET="fixture-only",
        )
        env.start()
        self.addCleanup(env.stop)
        self.now = 10000
        self.fetch = Mock()
        self.wake = Mock()
        self.redirect = "https://example.org/google/callback"
        self.api = TestClient(
            build(
                "a" * 32,
                self.control,
                self.wake,
                web=Path("web/public"),
                fetch=self.fetch,
                redirect=self.redirect,
            )
        )
        self.auth = {"Authorization": "Bearer " + "a" * 32}
        self.config = {
            "client_id": "test.apps.googleusercontent.com",
            "client_secret": "fixture-only",
        }
        self.job = uid()

    def control(self, action, body=None):
        return transact(self.root, action, body or {}, now=self.now)

    def start(self, job=None):
        r = self.api.post("/api/google/start", json={"job": job}, headers=self.auth)
        r.raise_for_status()
        return r.json()

    def finish(self, state, code="mock-code", scopes=SCOPES):
        with (
            patch(
                "cloudfolk.google_link.httpx.post",
                return_value=reply(
                    {
                        "scope": " ".join(scopes),
                        "refresh_token": "private-fixture",
                        "access_token": "ephemeral",
                    }
                ),
            ) as token,
            patch(
                "cloudfolk.google_link.httpx.get",
                return_value=reply({"emailAddress": "fake@example.org"}),
            ),
        ):
            r = self.api.post(
                "/api/google/finish",
                json=dict(state=state, code=code),
                headers=self.auth,
            )
            if r.status_code == 200:
                self.assertEqual(
                    token.call_args.kwargs["data"]["redirect_uri"], self.redirect
                )
                self.assertTrue(token.call_args.kwargs["data"]["code_verifier"])
            return r

    def test_only_the_deployment_can_configure_google(self):
        url = "/api/google/start"
        self.assertEqual(
            self.api.post(url, json=self.config, headers=self.auth).status_code, 422
        )
        with patch.dict(os.environ, GOOGLE_CLIENT_SECRET=""):
            self.assertFalse(self.control("google_status")["configured"])
            self.assertEqual(
                self.api.post(url, json={}, headers=self.auth).status_code, 409
            )
            tool = PersonalTools(self.control, self.fetch, self.job)
            self.assertIn("unavailable", tool(dict(action="gmail_search"))["error"])
            self.assertFalse(tool.needs_google)
        self.finish(self.start()["state"]).raise_for_status()
        from cloudfolk.google_link import decrypt, open_grant

        blob = self.control("google_grant")
        self.assertNotIn("client_secret", decrypt(blob))
        self.assertEqual(open_grant(blob)["client_secret"], "fixture-only")
        with patch.dict(
            os.environ, GOOGLE_CLIENT_ID="rotated.apps.googleusercontent.com"
        ):
            self.assertFalse(self.control("google_status")["connected"])
            self.assertIsNone(self.control("google_grant"))

    def test_state_expiry_scope_denial_and_replay(self):
        self.assertEqual(
            self.api.post("/api/google/start", json=self.config).status_code, 401
        )
        link = self.start()
        url = urlsplit(link["url"])
        self.assertEqual(url.hostname, "accounts.google.com")
        params = parse_qs(url.query)
        self.assertEqual(params["code_challenge_method"], ["S256"])
        self.assertEqual(params["redirect_uri"], [self.redirect])
        self.assertNotIn("fixture-only", str(link))
        self.assertEqual(self.finish("x" * 36).status_code, 409)
        self.now += 601
        self.assertEqual(self.finish(link["state"]).status_code, 409)
        state = self.start()["state"]
        self.assertEqual(self.finish(state, code="").status_code, 409)
        self.assertEqual(self.finish(state).status_code, 409)
        self.assertEqual(
            self.finish(self.start()["state"], scopes=SCOPES[:1]).status_code, 409
        )
        self.assertFalse(self.control("google_status")["connected"])

    def test_connect_resumes_only_blocked_job_and_disconnect_stops_google(self):
        self.control(
            "submit", dict(id=self.job, prompt="notify on replies", thread=uid())
        )
        self.control("claim")
        tool = PersonalTools(self.control, self.fetch, self.job)
        self.assertIn(
            "error", tool(dict(action="watch_replies", query="subject:Orion"))
        )
        self.assertTrue(tool.needs_google)
        self.fetch.assert_not_called()
        self.control("complete", dict(id=self.job, answer="Connect", needsGoogle=True))
        state = self.start(self.job)["state"]
        self.finish(state).raise_for_status()
        self.assertEqual(self.finish(state).status_code, 409)
        self.wake.assert_called_once()
        job = self.control("claim")
        self.assertEqual(job["id"], self.job)
        self.assertTrue(job["resumeGoogle"])
        self.assertNotIn("answer", job)
        self.assertFalse(self.control("resume_google", dict(id=self.job)))
        public = self.api.get("/api/state", headers=self.auth).text
        for secret in ["private-fixture", "fixture-only", "ephemeral", "mock-code"]:
            self.assertNotIn(secret, public)
            self.assertNotIn(secret, (self.root / "google.enc").read_text())
        for kind in ["replies", "gmail", "calendar", "web"]:
            self.control("watch", dict(id=uid(), source=kind, query="test", url=""))
        with patch("cloudfolk.google_link.httpx.post", return_value=reply({})):
            self.api.delete("/api/google", headers=self.auth).raise_for_status()
        self.assertIsNone(self.control("google_grant"))
        self.assertEqual(
            [w["source"] for w in self.control("view")["watches"]], ["web"]
        )

    def test_thread_only_incoming_messages_trigger_once(self):
        self.finish(self.start()["state"]).raise_for_status()
        messages = []

        def handler(req):
            if req.url.host == "oauth2.googleapis.com":
                return reply({"access_token": "test"})
            self.assertEqual(req.method, "GET")
            if req.url.path.endswith("/threads"):
                return reply({"threads": [{"id": "abc"}]})
            self.assertTrue(req.url.path.endswith("/threads/abc"))
            self.assertEqual(req.url.params["format"], "metadata")
            return reply({"messages": messages})

        def add(key, label):
            messages.append(
                dict(
                    id=key,
                    labelIds=[label],
                    payload={"headers": [{"name": "Subject", "value": "Orion"}]},
                )
            )

        def fetch(source, query, url):
            with httpx.Client(transport=httpx.MockTransport(handler)) as c:
                return google_items(
                    source,
                    query,
                    c,
                    datetime.now(timezone.utc),
                    dict(client_id="mock", client_secret="mock", refresh_token="mock"),
                )

        add("original", "SENT")
        add("before", "INBOX")
        tool = PersonalTools(self.control, fetch, self.job)
        call = dict(action="watch_replies", query="subject:Orion")
        key = tool(call)["id"]
        self.assertEqual(tool(call)["id"], key)
        self.assertEqual(len(self.control("view")["watches"]), 1)
        for label in ("DRAFT", "SENT", "SPAM", "TRASH"):
            add(label, label)
        check(self.control, fetch, key, True)
        self.assertFalse(self.control("view")["jobs"])
        add("later", "INBOX")
        for _ in range(2):
            check(self.control, fetch, key, True)
        (event,) = self.control("view")["jobs"]
        self.assertEqual(event["prompt"], "New Gmail reply")
        self.assertIn("Orion", event["answer"])
        self.assertTrue(tool(dict(action="stop_watch", id=key))["stopped"])
        self.assertIsNone(check(self.control, fetch, key, True))
        self.assertFalse(self.control("view")["watches"])

    def test_ambiguous_thread_not_created_and_no_arbitrary_commands(self):
        self.finish(self.start()["state"]).raise_for_status()
        self.fetch.return_value = [
            dict(thread=n, title="Test", detail=n) for n in ["aa", "bb"]
        ]
        tool = PersonalTools(self.control, self.fetch, self.job)
        self.assertFalse(
            tool(dict(action="watch_replies", query="subject:Test"))["created"]
        )
        self.assertIn("error", tool(dict(action="watch_gmail", query="subject:Test")))
        self.assertIn("error", tool(dict(action="google_grant")))
        self.assertFalse(self.control("view")["watches"])
        for _ in range(2):
            self.assertTrue(
                tool(dict(action="remember", text="I like short replies"))["saved"]
            )
        self.assertEqual(len(self.control("notes")), 1)
