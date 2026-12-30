"""Loopback-only demo. No shell, model requests, or cloud resources."""

import asyncio
import os
from contextlib import asynccontextmanager
from pathlib import Path
from threading import Lock
from uuid import uuid4

from cloudfolk.gateway import build
from cloudfolk.ledger import transact
from cloudfolk.watches import check
from cloudfolk.workspace_files import operate

root = Path(os.getenv("CLOUDFOLK_DEMO_DIR", ".local"))
lock = Lock()


def control(op, data):
    with lock:
        if op.startswith("files_"):
            home = root / "demo-home"
            home.mkdir(parents=True, exist_ok=True)
            return operate(
                root,
                op,
                data,
                home,
                pause=lambda _: None,
                reload=lambda: None,
                commit=lambda: None,
            )
        return transact(root, op, data)


def sample(source, query, url):
    if source != "sample":
        raise ValueError("Offline preview")
    return [
        dict(
            id="sample",
            version=str(uuid4()),
            title="Sample calendar change",
            detail="Demo · Project review moved to Friday at 10 AM.",
        )
    ]


async def worker():
    while True:
        for key in control("due", {}):
            check(control, sample, key)
        if control("tick", {}):
            job = control("claim", {})
            await asyncio.sleep(0.6)
            thread = [
                j for j in control("view", {})["jobs"] if j["thread"] == job["thread"]
            ]
            text = "Offline preview · No model or external tools are connected."
            if job.get("schedule"):
                text += " Your scheduled prompt arrived."
            elif len(thread) > 1:
                text += (
                    " I saved this conversation locally. Your first message was “"
                    + thread[0]["prompt"][:160]
                    + "”."
                )
            else:
                text += " This chat is saved on this device. Refresh the page or schedule another message to try it out."
            if job.get("memory"):
                text += "\n\nMatching memory (offline preview)\n" + "\n".join(
                    job["memory"]
                )
            control("complete", {"id": job["id"], "answer": text})
        await asyncio.sleep(0.3)


@asynccontextmanager
async def lifespan(app):
    task = asyncio.create_task(worker())
    try:
        yield
    finally:
        task.cancel()


app = build(
    "",
    control,
    lambda: None,
    demo=True,
    agent="Offline preview",
    lifespan=lifespan,
    fetch=sample,
)
