import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock
from uuid import uuid4

from fastapi.testclient import TestClient

from cloudfolk.gateway import build
from cloudfolk.ledger import TURN_TIMEOUT, Conflict, transact


class TestCloudfolk(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.msg = {
            "id": str(uuid4()),
            "thread": str(uuid4()),
            "prompt": "Save my notes",
        }
        self.key = {"id": self.msg["id"]}
        self.clock = 1_000_000
        self.spawn = Mock()
        self.auth = {"Authorization": "Bearer " + "a" * 32}
        self.api = TestClient(
            build("a" * 32, self.op, self.spawn, web=Path("web/public"))
        )

    def op(self, action, body=None):
        return transact(self.root, action, body or {}, now=self.clock)

    def test_unauthorized_and_invalid_never_dispatch(self):
        self.assertEqual(401, self.api.get("/api/state").status_code)
        self.assertEqual(401, self.api.post("/api/messages", json=self.msg).status_code)
        for invalid in [
            dict(prompt=" "),
            dict(thread="../../escape"),
            dict(prompt="x" * 8001),
            dict(status="done"),
        ]:
            self.assertEqual(
                422,
                self.api.post(
                    "/api/messages", json={**self.msg, **invalid}, headers=self.auth
                ).status_code,
            )
        self.spawn.assert_not_called()

    def test_disconnected_after_commit(self):
        self.spawn.side_effect = TimeoutError()
        r = self.api.post("/api/messages", headers=self.auth, json=self.msg)
        self.assertEqual(503, r.status_code)
        self.assertTrue(self.op("tick"))
        self.spawn.side_effect = None
        self.assertEqual(
            202,
            self.api.post(
                "/api/messages", headers=self.auth, json=self.msg
            ).status_code,
        )
        self.assertEqual(
            409,
            self.api.post(
                "/api/messages",
                headers=self.auth,
                json={**self.msg, "prompt": "different"},
            ).status_code,
        )
        self.assertEqual(1, len(self.op("view")["jobs"]))
        self.assertEqual(self.msg["id"], self.op("claim")["id"])
        self.assertIsNone(self.op("claim"))
        self.op("bind", {**self.key, "box": "sx-one"})
        self.op("complete", {**self.key, "answer": "saved"})
        self.assertIsNone(self.op("claim"))
        self.assertEqual("saved", self.op("submit", self.msg)["answer"])
        self.op("submit", {**self.msg, "id": str(uuid4())})
        self.assertEqual("sx-one", self.op("claim")["box"])
        with self.assertRaises(Conflict):
            self.op("complete", {**self.key, "answer": "stale"})

    def test_only_one_wake_per_occurrence(self):
        for daily in (True, False):
            self.op(
                "schedule",
                {**self.msg, "id": str(uuid4()), "at": self.clock + 60, "daily": daily},
            )
        self.assertFalse(self.op("tick"))
        self.clock += 60
        for _ in range(3):
            self.assertTrue(self.op("tick"))
        self.assertEqual(2, len(self.op("view")["jobs"]))
        self.clock += 3 * 86400
        self.op("tick")
        self.assertEqual(3, len(self.op("view")["jobs"]))
        r = self.op("view")["routines"][0]
        self.assertEqual(self.clock + 86400, r["next"])
        self.op("remove", {"id": r["id"]})
        self.clock += 86400
        self.op("tick")
        self.assertEqual(3, len(self.op("view")["jobs"]))

    def test_worker_loss_needs_review(self):
        self.op("submit", self.msg)
        self.op("claim")
        self.op("submit", {**self.msg, "id": str(uuid4())})
        self.clock += TURN_TIMEOUT + 601
        self.assertFalse(self.op("tick"))
        self.assertIsNone(self.op("claim"))
        self.assertEqual("inspect", self.op("view")["jobs"][0]["status"])
        with self.assertRaises(Conflict):
            self.op("complete", {**self.key, "answer": "late"})
        self.op("resolve", self.key)
        self.assertNotEqual(self.msg["id"], self.op("claim")["id"])

    def test_rebuild_only_when_idle(self):
        self.op("submit", self.msg)
        path = "/api/computer/" + str(uuid4())
        self.assertEqual(409, self.api.post(path, headers=self.auth).status_code)
        self.op("claim")
        self.assertEqual(409, self.api.post(path, headers=self.auth).status_code)
        self.op("complete", {**self.key, "answer": "done"})
        for _ in range(2):
            self.assertEqual(202, self.api.post(path, headers=self.auth).status_code)
        self.assertEqual("rebuild", self.op("claim")["operation"])
        self.assertEqual(2, len(self.op("view")["jobs"]))
