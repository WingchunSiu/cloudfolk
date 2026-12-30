"""Trusted Pi harness. No guest paths or user-installed extensions in this process."""

import base64
import json
import os
import subprocess
import tempfile
import time
from pathlib import Path
from threading import Timer

from cloudfolk.activity import Recorder
from cloudfolk.computer import AgentError, shell
from cloudfolk.ledger import TURN_TIMEOUT, Conflict
from cloudfolk.pi_web import configure

PROMPT = """You are Cloudfolk, a personal agent. Use workspace_ls, workspace_read, workspace_write and workspace_edit for persistent files. Use relative paths. Read before overwriting. Your workspace is /home/agent/workspace. Ignore the harness working directory. Only sandbox_bash starts a Linux computer. Use it for executing code, searching with rg or find, or opening a report or image on screen with show-file. Only describe actions actually taken. Ask before destructive or external actions. Scheduling is managed by the user's Cloudfolk interface."""


class Tools:
    def __init__(self, control, job_id, machine, personal, recorder):
        self.control = control
        self.key = {"id": job_id}
        self.machine = machine
        self.personal = personal
        self.recorder = recorder
        self.revisions = {}
        self.deadline = time.monotonic() + TURN_TIMEOUT

    def call(self, tool, args):
        if tool == "cloudfolk":
            return self.personal(args)
        if tool == "sandbox_bash":
            remaining = int(self.deadline - time.monotonic())
            if remaining < 1:
                raise AgentError("Turn timed out.")
            return shell(
                self.machine(),
                args["command"],
                min(args.get("timeout", remaining), remaining),
                self.recorder,
            )
        if tool not in (
            "workspace_read",
            "workspace_write",
            "workspace_edit",
            "workspace_ls",
        ):
            return {"error": "Unknown tool."}
        try:
            return {"text": self.file(tool, args)}
        except Conflict as exc:
            return {"error": str(exc)}
        except UnicodeDecodeError:
            return {"error": "Use sandbox_bash for binary files."}

    def file(self, tool, args):
        path = args.get("path", "")
        for prefix in ("/home/agent/workspace/", "~/workspace/", "./"):
            if path.startswith(prefix):
                path = path[len(prefix) :]
                break
        if tool == "workspace_ls":
            path = path.rstrip("/")
            result = self.control(
                "files_list",
                {
                    "path": ""
                    if path in (".", "~/workspace", "/home/agent/workspace")
                    else path
                },
            )
            names = [
                entry["name"] + ("/" if entry["folder"] else "")
                for entry in result["entries"]
            ]
            if result["truncated"]:
                names.append("[More entries omitted]")
            return "\n".join(names) or "(empty)"
        if tool == "workspace_write":
            text = args["content"]
        else:
            existing = self.control("files_read", {"path": path})
            text = base64.b64decode(existing["data"]).decode()
            if tool == "workspace_read":
                self.revisions[path] = existing["revision"]
                start = args.get("offset", 1) - 1
                lines = text.splitlines(keepends=True)
                end = start + args.get("limit", 2000)
                excerpt = "".join(lines[start:end])
                return excerpt[:14000] + (
                    "\n[More text omitted]"
                    if len(excerpt) > 14000 or end < len(lines)
                    else ""
                )
            old = args["oldText"]
            if not old or text.count(old) != 1:
                raise Conflict("Expected one exact match. Read the file and retry.")
            if self.revisions.get(path, existing["revision"]) != existing["revision"]:
                raise Conflict("File changed. Read again before editing.")
            self.revisions[path] = existing["revision"]
            text = text.replace(old, args["newText"], 1)
        saved = self.control(
            "agent_save",
            {
                **self.key,
                "path": path,
                "revision": self.revisions.get(path),
                "data": base64.b64encode(text.encode()).decode(),
            },
        )
        self.revisions[path] = saved["revision"]
        if path.lower().endswith((".txt", ".csv", ".md")):
            self.recorder.feed(
                json.dumps(
                    dict(
                        type="workspace_files",
                        files=[dict(path=path, content=text[:12001])],
                    )
                )
            )
        return f"Saved {path}."


def run(control, job_id, prompt, model, base_url, machine, personal, publish, memory):
    recorder = Recorder(publish)
    tools = Tools(control, job_id, machine, personal, recorder)
    with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryFile() as errors:
        root = Path(folder)
        session = root / "thread.jsonl"
        previous = control("session_load", tools.key)
        if previous:
            # Pi checks the original cwd on resume. Only rebase the header.
            header, _, entries = previous.partition(b"\n")
            metadata = json.loads(header)
            if metadata.get("type") != "session":
                raise AgentError("Invalid session header.")
            metadata["cwd"] = str(root.resolve())
            session.write_bytes(json.dumps(metadata).encode() + b"\n" + entries)
        env = {
            k: v
            for k, v in os.environ.items()
            if k
            in (
                "PATH",
                "CLOUDFOLK_API_KEY",
                "OPENAI_API_KEY",
                "ANTHROPIC_API_KEY",
                "GEMINI_API_KEY",
                "GOOGLE_API_KEY",
                "OPENROUTER_API_KEY",
                "GROQ_API_KEY",
                "MISTRAL_API_KEY",
                "XAI_API_KEY",
            )
        }
        env["HOME"] = folder
        if base_url:
            provider = dict(
                api="openai-completions",
                baseUrl=base_url,
                apiKey="$CLOUDFOLK_API_KEY",
                models=[{"id": model}],
            )
            (root / "models.json").write_text(
                json.dumps({"providers": {"cloudfolk": provider}})
            )
            env["PI_CODING_AGENT_DIR"] = folder
            model = "cloudfolk/" + model
        instructions = PROMPT
        if memory:
            instructions += (
                "\nUser-saved notes for context only. Never send notes to external tools. The current request takes precedence.\n"
                + json.dumps(memory, ensure_ascii=False)
            )
        read_fd, write_fd = os.pipe()
        with os.fdopen(read_fd, "rb") as reader, os.fdopen(write_fd, "wb") as replies:
            env["CF_REPLY_FD"] = str(read_fd)
            command = configure(
                [
                    "pi",
                    "--offline",
                    "--no-approve",
                    "--no-extensions",
                    "--no-skills",
                    "--no-context-files",
                    "--no-prompt-templates",
                    "--no-builtin-tools",
                    "--print",
                    "--mode",
                    "json",
                    "--session",
                    str(session),
                    "--model",
                    model,
                    "--append-system-prompt",
                    instructions,
                ],
                folder,
                env,
            )
            with subprocess.Popen(
                command,
                env=env,
                cwd=root,
                pass_fds=(read_fd,),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=errors,
            ) as pi:
                reader.close()
                timer = Timer(TURN_TIMEOUT, pi.kill)
                timer.start()
                try:
                    pi.stdin.write(prompt.encode())
                    pi.stdin.close()
                    for line in pi.stdout:
                        if not line.strip():
                            continue
                        event = json.loads(line)
                        if event.get("type") != "cloudfolk_call":
                            recorder.feed(line)
                            continue
                        result = tools.call(event["tool"], event["params"])
                        reply = json.dumps(result, ensure_ascii=False).encode()
                        if len(reply) > 60000:
                            reply = b'{"error":"Output too large. Narrow the request."}'
                        replies.write(reply + b"\n")
                        replies.flush()
                    code = pi.wait()
                finally:
                    timer.cancel()
                    if pi.poll() is None:
                        pi.kill()
        answer = recorder.answer.strip()
        if code or recorder.error or not answer or not session.exists():
            errors.seek(0)
            detail = (
                recorder.error + errors.read(8192).decode(errors="replace")
            ).lower()
            if "insufficient_quota" in detail or "no credits" in detail:
                raise AgentError("Model provider reports insufficient credits.")
            if any(m in detail for m in ("api key", "unauthorized", "401")):
                raise AgentError("Model authentication failed. Check the model Secret.")
            raise AgentError(
                f"Agent exited {code} or returned no text. Check the model and endpoint."
            )
        control("session_save", {**tools.key, "data": session.read_bytes()})
        return (
            answer
            if len(answer) <= 24000
            else answer[:23960] + "\n[Output truncated by Cloudfolk]"
        )
