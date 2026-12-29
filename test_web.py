import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from activity import Recorder
from guest.pi_web import FETCH, SEARCH, configure, display_result


class WebTools(unittest.TestCase):
    def test_only_the_managed_mcp_config_is_loaded(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "models.json").write_text('{"providers":{}}')
            (root / "mcp.json").write_text('{"mcpServers":{"other":{}}}')
            env = {"PI_CODING_AGENT_DIR": tmp}
            command = configure(
                [
                    "pi",
                    "--no-approve",
                    "--no-extensions",
                    "--append-system-prompt",
                    "Personal agent.",
                ],
                tmp,
                env,
            )
            self.assertIn("builtin:mcp", command)
            self.assertIn("--no-extensions", command)
            self.assertEqual(
                [SEARCH, FETCH],
                [
                    tool
                    for tool in command[command.index("--tools") + 1].split(",")
                    if tool.startswith("mcp__")
                ],
            )
            new = Path(env["PI_CODING_AGENT_DIR"])
            self.assertEqual(
                (root / "models.json").read_bytes(), (new / "models.json").read_bytes()
            )
            servers = json.loads((new / "mcp.json").read_text())["mcpServers"]
            self.assertEqual(list(servers), ["parallel"])
            self.assertEqual(servers["parallel"]["exposure"], "hidden")
            self.assertEqual(
                servers["parallel"]["toolExposure"],
                {"web_search": "direct", "web_fetch": "direct"},
            )
            self.assertIn("other", (root / "mcp.json").read_text())

    def test_recorder_limits_mcp_detail_to_public_hostnames(self):
        snapshots = []
        recorder = Recorder(snapshots.append)
        for tool, args in [
            (SEARCH, {"objective": "private prompt"}),
            (FETCH, {"urls": ["https://example.org/path?session=private"]}),
        ]:
            recorder.feed(
                json.dumps(
                    dict(
                        type="tool_execution_start",
                        toolName=tool,
                        toolCallId=tool,
                        args=args,
                    )
                )
            )
            recorder.feed(
                json.dumps(
                    dict(
                        type="tool_execution_end",
                        toolName=tool,
                        toolCallId=tool,
                        isError=tool == SEARCH,
                        result={"content": [{"type": "text", "text": "private"}]},
                    )
                )
            )
        self.assertNotIn("private", json.dumps(snapshots))
        self.assertEqual(
            [(a["tool"], a["status"], a["detail"]) for a in snapshots[-1]["actions"]],
            [("web_search", "error", "Parallel"), ("web_fetch", "done", "example.org")],
        )

    def test_viewer_uses_real_sources_and_ignores_errors(self):
        with TemporaryDirectory() as tmp:
            marker = Path(tmp) / "view.json"
            body = {
                "results": [
                    {
                        "title": "FAQ",
                        "url": "https://example.org/faq?q=private#anchor",
                        "excerpts": ["private"],
                    },
                    {"url": "file:///private"},
                ]
            }
            event = dict(
                toolName=FETCH,
                result={"content": [{"type": "text", "text": json.dumps(body)}]},
            )
            display_result({**event, "isError": True}, marker)
            self.assertFalse(marker.exists())
            display_result(event, marker)
            self.assertEqual(
                json.loads(marker.read_text())["hits"],
                [["FAQ", "https://example.org/faq"]],
            )
