"""Real, disposable Modal lifecycle check. Never opens a user's home."""

from time import monotonic
from uuid import uuid4

import modal


def execute(box, command):
    start = monotonic()
    proc = box.exec("sh", "-ec", command, timeout=40)
    if proc.wait() != 0:
        raise RuntimeError(proc.stderr.read())
    print(proc.stdout.read().strip(), round(monotonic() - start, 2), "s", flush=True)


def check(persistent):
    name = "cf-test-" + uuid4().hex[:12]
    with modal.App("cloudfolk-smoke").run() as app:
        modal.Volume.objects.create(name, version=2)
        try:
            home = modal.Volume.from_name(name)
            for index in range(2):
                opts = (
                    dict(
                        timeout=None,
                        _experimental_persistent=True,
                        experimental_options={
                            "persistent_sandbox_session_timeout": 180,
                            "persistent_sandbox_session_idle_timeout": 90,
                        },
                    )
                    if persistent
                    else dict(timeout=180)
                )
                box = modal.Sandbox.create(
                    app=app,
                    name=name + str(index),
                    volumes={"/home/agent": home},
                    **opts,
                )
                try:
                    if index == 0:
                        execute(
                            box,
                            "echo saved >/home/agent/file; touch /root/installed; sync /home/agent; echo wrote",
                        )
                        if persistent:
                            box._experimental_pause(wait=True)
                            print("pause returned", flush=True)
                            same = modal.Sandbox.from_id(box.object_id)
                            execute(
                                same,
                                "test -e /root/installed; grep saved /home/agent/file; echo resumed",
                            )
                    else:
                        execute(
                            box,
                            "test ! -e /root/installed; grep saved /home/agent/file; echo replaced",
                        )
                finally:
                    box.terminate(wait=True)
        finally:
            modal.Volume.objects.delete(name)


if __name__ == "__main__":
    import sys

    check("--ephemeral" not in sys.argv)
