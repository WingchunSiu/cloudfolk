"""A small, billable Modal experiment, run with Python 3.11 and modal==1.7.2.dev14.

Run: python probe.py > observations.json
Uses a new Volume and disposable Sandboxes. No model calls or user files.
"""

import json
import sys
from time import perf_counter
from uuid import uuid4

import modal

HOME = "/home/agent"
READ = "cat /home/agent/note; if test -e /root/marker; then echo present; else echo absent; fi"


def command(box, script):
    p = box.exec("sh", "-ec", script, timeout=30)
    if p.wait():
        raise RuntimeError(p.stderr.read())
    return p.stdout.read()


def measure():
    name = "cf-essay-" + uuid4().hex[:12]
    rows = []
    with modal.App("cloudfolk-essay-probe").run() as app:
        modal.Volume.objects.create(name, version=2)
        try:
            home = modal.Volume.from_name(name)

            def create():
                return modal.Sandbox.create(
                    app=app,
                    timeout=None,
                    _experimental_persistent=True,
                    volumes={HOME: home},
                    experimental_options={
                        "persistent_sandbox_session_timeout": 240,
                        "persistent_sandbox_session_idle_timeout": 90,
                    },
                )

            for n in range(5):
                row = {}
                note = f"trial-{n}\n"

                def timed(label, func):
                    start = perf_counter()
                    value = func()
                    row[label] = round((perf_counter() - start) * 1000)
                    return value

                box = create()
                try:
                    command(
                        box,
                        f"touch /root/marker; echo trial-{n} > {HOME}/note; sync {HOME}",
                    )
                    expected = note + "present\n"
                    if timed("warm", lambda: command(box, READ)) != expected:
                        raise RuntimeError("Setup failed")
                    timed("pause", lambda: box._experimental_pause(wait=True))
                    saved = timed(
                        "external_read", lambda: b"".join(home.read_file("note"))
                    )
                    if saved.decode() != note:
                        raise RuntimeError("Volume read failed")
                    same = modal.Sandbox.from_id(box.object_id)
                    if timed("resume", lambda: command(same, READ)) != expected:
                        raise RuntimeError("Paused root or mounted file missing")
                finally:
                    box.terminate(wait=True)

                start = perf_counter()
                other = create()
                try:
                    result = command(other, READ)
                    row["replacement"] = round((perf_counter() - start) * 1000)
                    if result != note + "absent\n":
                        raise RuntimeError("Unexpected state on fresh root")
                finally:
                    other.terminate(wait=True)
                rows.append(row)
                print(f"trial {n + 1}: {row}", file=sys.stderr, flush=True)
        finally:
            modal.Volume.objects.delete(name)
    return rows


if __name__ == "__main__":
    print(
        json.dumps(
            {"sdk": modal.__version__, "unit": "ms", "trials": measure()}, indent=2
        )
    )
