"""Modal deployment for one owner. Run from this directory after building the UI."""

import os
from pathlib import Path

import modal

from cloudfolk import harness
from cloudfolk.activity import live_updates
from cloudfolk.computer import IMAGE, SANDBOX, AgentError, create, run_custom
from cloudfolk.gateway import build
from cloudfolk.google_link import open_grant
from cloudfolk.ledger import TURN_TIMEOUT, transact
from cloudfolk.personal import PersonalTools
from cloudfolk.sources import SourceError, fetch
from cloudfolk.watches import check
from cloudfolk.workspace_files import operate, session

NAME = os.environ.get("CLOUDFOLK_APP", "cloudfolk")
MODEL = os.environ.get("CLOUDFOLK_MODEL", "openai/gpt-4.1-mini")
CUSTOM = os.environ.get("CLOUDFOLK_IMAGE")
MODEL_SECRET = os.environ.get("CLOUDFOLK_MODEL_SECRET", NAME + "-model")
KEY = modal.Secret.from_name(NAME + "-google-key")
GOOGLE_SECRETS = [KEY]
if oauth_name := os.getenv("CLOUDFOLK_GOOGLE_OAUTH_SECRET"):
    GOOGLE_SECRETS.append(modal.Secret.from_name(oauth_name))
BASE_URL = os.getenv("CLOUDFOLK_BASE_URL")
app = modal.App(NAME)
# Pass only non-sensitive configuration. Provider and access secrets stay separate.
settings = {
    k: v
    for k, v in os.environ.items()
    if k
    in (
        "CLOUDFOLK_APP",
        "CLOUDFOLK_PUBLIC_URL",
        "CLOUDFOLK_GOOGLE_OAUTH_SECRET",
        "CLOUDFOLK_MODEL",
        "CLOUDFOLK_MODEL_SECRET",
        "CLOUDFOLK_IMAGE",
        "CLOUDFOLK_BASE_URL",
    )
}
disk = modal.Volume.from_name(NAME + "-control", create_if_missing=True, version=2)
home = modal.Volume.from_name(NAME + "-home", create_if_missing=True, version=2)


def runtime(base):
    return (
        base.pip_install(
            "fastapi==0.135.1",
            "httpx==0.28.1",
            "tzdata==2025.2",
            "cryptography==46.0.7",
        )
        .env(settings)
        .add_local_python_source("cloudfolk")
        .add_local_file(
            Path(__file__).parent / "cloudfolk/pi_tools.ts",
            "/root/cloudfolk/pi_tools.ts",
        )
        .add_local_dir(SANDBOX, "/root/sandbox", ignore=["**/__pycache__/**"])
    )


code = runtime(modal.Image.debian_slim(python_version="3.11"))
worker_image = (
    code
    if CUSTOM
    else runtime(
        modal.Image.from_registry("node:24-bookworm-slim", add_python="3.11")
        .apt_install("git", "ca-certificates")
        .run_commands(
            "npm install -g @earendil-works/pi-coding-agent@1.1.0",
            "pi --offline --version",
        )
    )
)
guest = modal.Image.from_registry(CUSTOM) if CUSTOM else IMAGE


@app.function(
    image=code,
    secrets=GOOGLE_SECRETS,
    volumes={"/journal": disk, "/mnt/agent-home": home},
    max_containers=1,
    scaledown_window=5,
)
def control(action: str, body: dict):
    disk.reload()
    if action in ("session_load", "session_save"):
        return session(
            Path("/journal"),
            Path("/mnt/agent-home"),
            action,
            body,
            home.reload,
            disk.commit,
        )
    if action.startswith("files_") or action == "agent_save":
        return operate(
            Path("/journal"),
            "files_save" if action == "agent_save" else action,
            body,
            Path("/mnt/agent-home"),
            writer=body["id"] if action == "agent_save" else None,
            pause=lambda key: modal.Sandbox.from_id(key)._experimental_pause(wait=True),
            reload=home.reload,
            commit=home.commit,
        )
    return transact(Path("/journal"), action, body, commit=disk.commit)


def get_box(previous):
    if previous:
        return modal.Sandbox.from_id(previous)
    try:
        return modal.Sandbox.from_name(NAME, "personal")
    except modal.exception.NotFoundError:
        return create(
            app,
            "personal",
            home,
            guest,
        )


@app.function(
    image=worker_image,
    secrets=[] if CUSTOM else [modal.Secret.from_name(MODEL_SECRET)],
    max_containers=1,
    timeout=TURN_TIMEOUT + 300,
    scaledown_window=5,
    retries=0,
)
def worker():
    job = control.remote("claim", {"native": not CUSTOM})
    if not job:
        return
    key = {"id": job["id"]}
    try:
        rebuild = job.get("operation") == "rebuild"
        if rebuild and job["box"]:
            modal.Sandbox.from_id(job["box"]).terminate(wait=True)
            control.remote("bind", {**key, "box": None})
            job["box"] = None
        box = None

        def machine():
            nonlocal box
            if box is None:
                box = get_box(job["box"])
                control.remote("bind", {**key, "box": box.object_id})
            return box

        if rebuild:
            box = machine()
            if box.exec("test", "-d", "/home/agent", timeout=60).wait():
                raise RuntimeError("Home is missing")
            control.remote(
                "complete",
                {
                    **key,
                    "answer": "Your new computer is ready. Open a previous chat to continue.",
                },
            )
            return

        def publish(trace):
            control.remote("progress", {**key, "trace": trace})

        personal = PersonalTools(control.remote, read_source, job["id"])
        prompt = job["prompt"]
        if job.get("resumeGoogle"):
            prompt = (
                "Google is now connected. Continue only the previously blocked Google request. Do not repeat completed actions. Original request: "
                + prompt
            )
        if CUSTOM:
            answer = run_custom(
                machine(),
                job["thread"],
                prompt,
                modal.Secret.from_name(MODEL_SECRET),
                TURN_TIMEOUT,
                job.get("memory"),
            )
        else:
            with live_updates(publish) as stream:
                answer = harness.run(
                    control.remote,
                    job["id"],
                    prompt,
                    MODEL,
                    BASE_URL,
                    machine,
                    personal,
                    stream,
                    job.get("memory"),
                )
    except Exception as exc:
        reason = str(exc) if isinstance(exc, AgentError) else type(exc).__name__
        control.remote(
            "error",
            {
                **key,
                "error": f"Interrupted. {reason} Check prior actions before continuing.",
            },
        )
        raise
    control.remote(
        "complete", {**key, "answer": answer, "needsGoogle": personal.needs_google}
    )


@app.function(
    image=code,
    timeout=90,
    max_containers=2,
    secrets=GOOGLE_SECRETS,
)
def google_read(source, query):
    if source not in ("gmail", "calendar", "find_thread", "replies"):
        return {"error": "Unsupported source."}
    try:
        encrypted = control.remote("google_grant", {})
        grant = open_grant(encrypted)
        return {"items": fetch(source, query, "", grant)}
    except SourceError as exc:
        if "Reconnect Google" in str(exc):
            control.remote("google_expired", {"grant": encrypted})
        return {"error": str(exc)}


@app.function(image=code, timeout=30, max_containers=3)
def public_page(query, url):
    try:
        return {"items": fetch("web", query, url)}
    except SourceError as exc:
        return {"error": str(exc)}


def read_source(source, query, url):
    try:
        if source == "web":
            result = public_page.remote(query, url)
        else:
            result = google_read.remote(source, query)
    except SourceError:
        raise
    except Exception:
        raise SourceError("Source timed out or could not start.") from None
    if "error" in result:
        raise SourceError(result["error"])
    return result["items"]


@app.function(image=code, timeout=145, max_containers=3, retries=0)
def poll_watch(key):
    check(control.remote, read_source, key)


@app.function(image=code, schedule=modal.Cron("* * * * *"), scaledown_window=2)
def sweep():
    if control.remote("tick", {}):
        worker.spawn()
    for key in control.remote("due", {}):
        poll_watch.spawn(key)


@app.function(
    image=code.add_local_dir("web/dist", "/web"),
    secrets=[modal.Secret.from_name(NAME + "-access")],
)
@modal.concurrent(max_inputs=20)
@modal.asgi_app()
def web():
    return build(
        os.environ["CLOUDFOLK_TOKEN"],
        control.remote,
        worker.spawn,
        agent="Custom" if CUSTOM else "Pi",
        web=Path("/web"),
        fetch=read_source,
        redirect=(os.getenv("CLOUDFOLK_PUBLIC_URL") or web.get_web_url()).rstrip("/")
        + "/google/callback",
    )
