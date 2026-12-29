"""Billable, disposable Modal test of state access across a pause and a rebuild.

Run from the repository root with: python smoke_state.py
No user data, model, deployed app or persistent credentials are required beyond
a configured Modal account. Only this test's two temporary Volumes are mounted.
"""

import io
import os
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

import modal


def require_paused(box):
    # With implicit wake disabled, an exec must fail while paused.
    try:
        shell(modal.Sandbox.from_id(box.object_id), "true")
    except modal.exception.SandboxPaused:
        return
    raise RuntimeError("Expected a paused Sandbox")


@contextmanager
def machine(app, home):
    box = modal.Sandbox.create(
        app=app,
        timeout=None,
        _experimental_persistent=True,
        volumes={"/home/agent": home},
        experimental_options={
            "persistent_sandbox_session_timeout": 300,
            "persistent_sandbox_session_idle_timeout": 120,
        },
    )
    try:
        yield box
    finally:
        box.terminate(wait=True)


def shell(box, script):
    proc = box.exec("sh", "-ec", script, timeout=30)
    if proc.wait():
        raise RuntimeError(proc.stderr.read())
    return proc.stdout.read()


def check():
    os.environ["MODAL_SANDBOX_EXPLICIT_RESUME"] = "1"
    with (
        modal.Volume.ephemeral(version=2) as journal,
        modal.Volume.ephemeral(version=2) as home,
    ):
        app = modal.App("cloudfolk-test-state")
        image = modal.Image.debian_slim(python_version="3.11").add_local_python_source(
            "ledger", "activity", "notes", "watches"
        )

        @app.function(
            image=image,
            volumes={"/journal": journal},
            max_containers=1,
            scaledown_window=2,
            serialized=True,
        )
        def control(action, body):
            from ledger import transact

            journal.reload()
            return transact(Path("/journal"), action, body, commit=journal.commit)

        with app.run():
            with machine(app, home) as first:
                shell(
                    first,
                    """mkdir -p /home/agent/workspace
                    echo Saturday > /home/agent/workspace/return.txt
                    touch /root/marker
                    sync /home/agent""",
                )
                first._experimental_pause(wait=True)
                require_paused(first)

                # Normal application path. Only the control Function sees the journal.
                note = "Tokyo hotel costs $145 per night."
                control.remote(
                    "remember",
                    dict(id=str(uuid4()), text=note, revision=0, pinned=True),
                )
                if control.remote("notes", {})[0]["text"] != note:
                    raise RuntimeError("Control note missing")
                control.remote(
                    "submit",
                    dict(
                        id=str(uuid4()),
                        thread=str(uuid4()),
                        prompt="Compare return dates.",
                    ),
                )
                if control.remote("claim", {})["memory"] != [note]:
                    raise RuntimeError("Claim did not select the note")
                print("Control Volume: saved, read and selected a note.", flush=True)

                # Separate SDK experiment, outside the app. No live workspace writer.
                key = "workspace/return.txt"
                if b"".join(home.read_file(key)) != b"Saturday\n":
                    raise RuntimeError("Could not read synced file")
                with home.batch_upload(force=True) as batch:
                    batch.put_file(io.BytesIO(b"Sunday\n"), "/" + key)
                if b"".join(home.read_file(key)) != b"Sunday\n":
                    raise RuntimeError("External write failed")
                require_paused(first)
                print("Sandbox still paused after external read and write.", flush=True)
                first._experimental_resume()
                if (
                    shell(
                        first,
                        "test -f /root/marker; cat /home/agent/workspace/return.txt",
                    )
                    != "Sunday\n"
                ):
                    raise RuntimeError("Resumed machine did not see the update")
                print("Resume: Sunday, root marker present.", flush=True)

            with machine(app, home) as second:
                if (
                    shell(
                        second,
                        "test ! -e /root/marker; cat /home/agent/workspace/return.txt",
                    )
                    != "Sunday\n"
                ):
                    raise RuntimeError("Replacement did not see the update")
                print("Rebuild: Sunday, root marker absent.", flush=True)


if __name__ == "__main__":
    check()
