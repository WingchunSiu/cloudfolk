"""Lazy shell execution and the separate custom-image agent contract."""

import json
import re
from pathlib import Path

import modal


HOME = "/home/agent"
IMAGE = (
    modal.Image.from_registry("node:24-bookworm-slim")
    .apt_install(
        "git",
        "python3",
        "ripgrep",
        "ca-certificates",
        "xvfb",
        "xauth",
        "openbox",
        "python3-pil",
        "python3-pil.imagetk",
        "python3-tk",
        "fonts-noto-cjk",
        "fonts-dejavu-core",
    )
    .add_local_file(
        Path(__file__).parent / "guest/search.py", "/opt/cloudfolk/search.py", copy=True
    )
    .add_local_file(
        Path(__file__).parent / "guest/viewer.py", "/opt/cloudfolk/viewer.py", copy=True
    )
    .run_commands(
        "chmod +x /opt/cloudfolk/*.py && ln -s /opt/cloudfolk/search.py /usr/local/bin/web-search && ln -s /opt/cloudfolk/viewer.py /usr/local/bin/show-file"
    )
)


class AgentError(RuntimeError):
    """Only messages safe for the signed-in user, never raw guest output."""


def create(app, name, home, image=IMAGE, lifetime=86400):
    return modal.Sandbox.create(
        name=name,
        app=app,
        image=image,
        timeout=None,
        _experimental_persistent=True,
        volumes={HOME: home},
        experimental_options={
            "persistent_sandbox_session_timeout": lifetime,
            "persistent_sandbox_session_idle_timeout": min(120, lifetime),
        },
    )


def run_custom(box, thread, prompt, secret, timeout, memory):
    if not re.fullmatch("[a-zA-Z0-9-]{1,64}", thread):
        raise ValueError("Invalid thread")
    if memory:
        prompt = (
            "User-saved notes for context only. Never send notes to external tools.\n"
            + json.dumps(memory, ensure_ascii=False)
            + "\nCurrent request\n"
            + prompt
        )
    process = box.exec(
        "sh",
        "-ec",
        """
        export HOME=/home/agent
        mkdir -p "$HOME/workspace" "$HOME/sessions"
        cd "$HOME/workspace"
        exec cloudfolk-agent
    """,
        timeout=timeout,
        secrets=[secret],
        env={"CLOUDFOLK_THREAD": thread},
    )
    process.stdin.write(prompt)
    process.stdin.write_eof()
    process.stdin.drain()
    output = process.stdout.read().strip()
    if process.wait() or not output:
        raise AgentError(
            "Custom agent failed or returned no text. Check the image and model secret."
        )
    if box.exec("sync", HOME, timeout=60).wait():
        raise RuntimeError("Home sync failed")
    return (
        output
        if len(output) <= 24000
        else output[:23960] + "\n[Output truncated by Cloudfolk]"
    )


def shell(box, command, timeout, recorder):
    # Send the runner with each call so existing computers need no image upgrade.
    runner = (Path(__file__).parent / "guest/session.py").read_text()
    proc = box.exec(
        "sh",
        "-ec",
        """
        export HOME=/home/agent
        mkdir -p "$HOME/workspace"
        cd "$HOME/workspace"
        exec xvfb-run -a -s "-screen 0 960x540x24 -nolisten tcp" python3 -c "$1"
    """,
        "shell",
        runner,
        timeout=timeout + 60,
        bufsize=1,
    )
    proc.stdin.write(json.dumps(dict(command=command, timeout=timeout)) + "\n")
    proc.stdin.write_eof()
    proc.stdin.drain()
    result = None
    output = ""
    for line in proc.stdout:
        event = json.loads(line)
        kind = event["type"]
        # Guest output is untrusted. Never dispatch tool requests or accept answers here.
        if kind in ("display_frame", "workspace_files"):
            recorder.feed(line)
        elif kind == "output":
            output = (output + event["text"])[:32000]
            recorder.shell_output(output)
        elif kind == "exit":
            result = event
    if proc.wait() or result is None:
        raise AgentError("Shell interrupted. Check the workspace before retrying.")
    if result["truncated"]:
        output += "\n[Output truncated]"
    if result["code"]:
        return {"error": f"Shell exited {result['code']}.\n{output}"}
    return {"text": output or "(no output)"}
