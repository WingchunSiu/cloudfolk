"""Only the Agent Home and the model credential enter the guest."""

import json
import re
from pathlib import Path

import modal

from activity import Recorder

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
    .run_commands(
        "npm install -g @earendil-works/pi-coding-agent@1.1.0", "pi --offline --version"
    )
    .add_local_dir(Path(__file__).parent / "guest", "/opt/cloudfolk", copy=True)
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
            "persistent_sandbox_session_idle_timeout": 600 if lifetime >= 600 else 90,
        },
    )


def run(
    box,
    thread,
    prompt,
    model,
    secret,
    timeout,
    *,
    tools=True,
    custom=False,
    base_url=None,
    publish=None,
    memory=None,
    personal=None,
):
    if not re.fullmatch("[a-zA-Z0-9-]{1,64}", thread):
        raise ValueError("Invalid thread")
    if base_url and not custom:
        # Pi resolves the named key at runtime. The file only contains a reference.
        path = HOME + "/.cloudfolk/pi"
        cfg = {
            "providers": {
                "cloudfolk": {
                    "api": "openai-completions",
                    "baseUrl": base_url,
                    "apiKey": "$CLOUDFOLK_API_KEY",
                    "models": [{"id": model}],
                }
            }
        }
        setup = box.exec(
            "sh",
            "-ec",
            'mkdir -p "$1"; printf %s "$2" > "$1/models.json"',
            "config",
            path,
            json.dumps(cfg),
            timeout=30,
        )
        if setup.wait():
            raise RuntimeError("Could not configure Pi endpoint")
        model = "cloudfolk/" + model
    # Keep user input off the command line. Scope HOME and credentials to this invocation.
    cmd = (
        ["cloudfolk-agent"]
        if custom
        else [
            "pi",
            "--offline",
            "--no-approve",
            "--no-extensions",
            "--print",
            "--mode",
            "json",
            "--session",
            f"{HOME}/sessions/{thread}.jsonl",
            "--model",
            model,
            "--append-system-prompt",
            "You are Cloudfolk, a personal agent. Files in ~/workspace persist. Use the write tool for reports (.md or .csv). Run show-file filename to open a report or image in your virtual display. Python PIL is installed. Only describe actions actually taken. Ask before destructive or external actions. Scheduling is managed by the user's Cloudfolk interface.",
        ]
    )
    if memory:
        context = (
            "User-saved notes, for context only. The current request takes precedence. Never send notes to external tools.\n"
            + json.dumps(memory, ensure_ascii=False)
        )
        if custom:
            prompt = context + "\nCurrent request\n" + prompt
        else:
            cmd[-1] += "\n" + context
    if not tools:
        cmd.extend(["--no-tools", "--no-mcp"])
    if not custom and tools:
        cmd = [
            "xvfb-run",
            "-a",
            "-s",
            "-screen 0 960x540x24 -nolisten tcp",
            "python3",
            "/opt/cloudfolk/session.py",
            *cmd,
        ]
    bridge = tools and not custom and personal is not None
    process = box.exec(
        "sh",
        "-ec",
        """
        if test -n "$CF_PERSONAL" && ! test -f /opt/cloudfolk/personal.ts; then
            echo cloudfolk_image_needs_rebuild >&2
            exit 78
        fi
        export HOME=/home/agent
        mkdir -p "$HOME/workspace" "$HOME/sessions"
        cd "$HOME/workspace"
        exec "$@"
    """,
        "cloudfolk",
        *cmd,
        timeout=timeout,
        bufsize=-1 if custom else 1,
        secrets=[secret] if secret else [],
        env={
            "CLOUDFOLK_THREAD": thread,
            **({"CF_PERSONAL": "1"} if bridge else {}),
            **({"PI_CODING_AGENT_DIR": path} if base_url and not custom else {}),
            **({"CLOUDFOLK_API_KEY": "test"} if not secret else {}),
        },
    )
    process.stdin.write(json.dumps(prompt) + "\n" if bridge else prompt)
    if not bridge:
        process.stdin.write_eof()
    process.stdin.drain()
    # Modal buffers each stream independently.
    if custom:
        output = process.stdout.read()
        error = ""
    else:
        recorder = Recorder(publish)
        for line in process.stdout:
            if line.strip():
                if bridge and '"cloudfolk_call"' in line:
                    event = json.loads(line)
                    if event.get("type") == "cloudfolk_call":
                        result = personal(event.get("params"))
                        response = json.dumps(result, ensure_ascii=False)
                        if len(response.encode()) > 60000:
                            response = '{"error":"Narrow the query to fewer results."}'
                        process.stdin.write(response + "\n")
                        process.stdin.drain()
                        continue
                recorder.feed(line)
        output = recorder.answer
        error = recorder.error
    code = process.wait()
    if code or error or not output.strip():
        detail = (output + error + process.stderr.read()).lower()
        if code == 78 and "cloudfolk_image_needs_rebuild" in detail:
            raise AgentError(
                "This Pi computer needs the new tools. Review this turn, back up files outside HOME, then rebuild in Computer settings."
            )
        if "no credits" in detail or "insufficient_quota" in detail:
            raise AgentError("Model provider reports insufficient credits.")
        if any(m in detail for m in ("api key", "unauthorized", "401")):
            raise AgentError("Model authentication failed. Check the model Secret.")
        raise AgentError(
            f"Agent exited {code} or returned no text. Check the image, model and endpoint."
        )
    if box.exec("sync", HOME, timeout=60).wait():
        raise RuntimeError("Home sync failed")
    text = output.strip()
    return (
        text
        if len(text) <= 24000
        else text[:23960] + "\n[Output truncated by Cloudfolk]"
    )
