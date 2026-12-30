import base64
import hashlib
import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, call

from fastapi.testclient import TestClient

from cloudfolk.gateway import build
from cloudfolk.workspace_files import LIMIT, operate


class TestWorkspaceFiles(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.home = self.root / "home"
        self.home.mkdir()
        self.file = self.home / "workspace/trips/plan.md"
        self.volume = Mock()
        self.spawn = Mock()
        self.client = TestClient(
            build("a" * 32, self.control, self.spawn, web=Path("web/public"))
        )
        self.addCleanup(self.spawn.assert_not_called)

    def control(self, action, body):
        return operate(
            self.root,
            action,
            body,
            self.home,
            pause=self.volume.pause,
            reload=self.volume.reload,
            commit=self.volume.commit,
        )

    def state(self, status):
        (self.root / "state.json").write_text(
            json.dumps({"box": "sb-1", "jobs": [{"status": status}]})
        )

    def post(self, action, path="trips/plan.md", **kw):
        return self.client.post(
            "/api/files/" + action,
            json=dict(path=path, **kw),
            headers={"Authorization": "Bearer " + "a" * 32},
        )

    def save(self, data, revision=None, path="trips/plan.md"):
        return self.post(
            "save", path, data=base64.b64encode(data).decode(), revision=revision
        )

    def test_authenticated_create_read_and_edit(self):
        for action in ("list", "read", "save"):
            self.assertEqual(
                self.client.post("/api/files/" + action, json={}).status_code, 401
            )
        self.assertEqual(self.post("list", "").json()["entries"], [])
        self.assertEqual(self.post("save", data="").status_code, 422)
        rev = self.save(b"").json()["revision"]
        self.assertEqual(rev, hashlib.sha256(b"").hexdigest())
        self.assertEqual(self.post("list", "").json()["entries"][0]["name"], "trips")
        self.assertEqual(
            self.post("list", "trips").json()["entries"][0]["name"], "plan.md"
        )
        self.file.chmod(0o754)
        self.state("done")
        self.volume.reset_mock()
        updated = self.save(b"\xff\x00", rev).json()
        self.assertEqual(
            self.volume.mock_calls, [call.pause("sb-1"), call.reload(), call.commit()]
        )
        self.assertEqual(self.file.stat().st_mode & 0o777, 0o754)
        self.assertEqual(self.post("read").json(), dict(updated, data="/wA="))
        self.assertEqual(self.save(b"stale", rev).status_code, 409)
        self.assertEqual(self.save(b"duplicate").status_code, 409)
        self.assertEqual(self.file.read_bytes(), b"\xff\x00")

    def test_running_and_unresolved_turns_allow_only_reads(self):
        rev = self.save(b"Saturday").json()["revision"]
        for status in ("running", "inspect"):
            self.state(status)
            self.volume.reset_mock()
            self.assertEqual(self.post("read").json()["revision"], rev)
            self.assertEqual(self.save(b"Sunday", rev).status_code, 409)
            self.assertEqual(self.volume.mock_calls, [call.reload()])
            self.assertEqual(self.file.read_bytes(), b"Saturday")

    def test_guest_change_visible_only_after_pause_and_reload(self):
        rev = self.save(b"Sunday").json()["revision"]
        self.state("done")
        self.volume.reset_mock()
        self.volume.reload.side_effect = lambda: self.file.write_bytes(b"Monday")
        self.assertEqual(self.save(b"Friday", rev).status_code, 409)
        self.assertEqual(self.volume.mock_calls, [call.pause("sb-1"), call.reload()])
        self.assertEqual(self.file.read_bytes(), b"Monday")

    def test_failed_pause_never_writes(self):
        self.state("done")
        self.volume.pause.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            self.save(b"Friday")
        self.assertFalse(self.file.exists())
        self.assertEqual(self.volume.mock_calls, [call.pause("sb-1")])

    def test_boundaries(self):
        self.state("done")
        self.assertEqual(self.post("save", data="?!", revision=None).status_code, 409)
        self.assertEqual(self.save(b"a" * (LIMIT + 1)).status_code, 409)
        for path in ("../sessions/x", "/etc", ".env", "trips//x", "trips/.hidden"):
            self.assertEqual(self.save(b"", path=path).status_code, 409)
        self.volume.pause.assert_not_called()
        folder = self.home / "workspace"
        folder.mkdir()
        other = self.home / "session"
        other.write_text("private")
        (folder / "link").symlink_to(other)
        (folder / "parent").symlink_to(self.home)
        os.link(other, folder / "alias")
        self.assertEqual(self.post("list", "").json()["entries"], [])
        for path in ("parent/session", "link", "alias"):
            self.assertEqual(self.post("read", path).status_code, 409)
            self.assertEqual(self.save(b"x", path=path).status_code, 409)
        self.assertEqual(other.read_text(), "private")
        (folder / "big").write_bytes(b"x" * (LIMIT + 1))
        self.assertEqual(self.post("read", "big").status_code, 409)
