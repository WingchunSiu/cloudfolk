"""Run one Pi invocation on a private virtual display. Nothing listens on TCP."""

import base64
import io
import json
import os
import stat
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from PIL import ImageGrab
from pi_web import configure, display_result

lock = threading.Lock()


def emit(line):
    with lock:
        sys.stdout.buffer.write(line)
        sys.stdout.buffer.flush()


def screen(stop):
    last = None
    ready = Path(os.environ["CF_VIEW"]).with_suffix(".ready")
    sampled = 0
    previous = 0
    while True:
        final = stop.wait(0.15)
        if final:
            marker = Path(os.environ["CF_VIEW"])
            # The first X font load can outlast a fast tool call.
            if not marker.exists():
                return
            for _ in range(20):
                try:
                    if ready.stat().st_mtime_ns >= marker.stat().st_mtime_ns:
                        break
                except FileNotFoundError:
                    pass
                time.sleep(0.1)
            time.sleep(0.1)
        try:
            stamp = ready.stat().st_mtime_ns
        except FileNotFoundError:
            stamp = 0
        if stamp and (final or previous != stamp or time.monotonic() - sampled > 1):
            previous = stamp
            sampled = time.monotonic()
            image = ImageGrab.grab()
            out = io.BytesIO()
            image.save(out, "JPEG", quality=84)
            if out.getvalue() != last:
                last = out.getvalue()
                emit(
                    (
                        json.dumps(
                            {
                                "type": "display_frame",
                                "image": base64.b64encode(last).decode(),
                            }
                        )
                        + "\n"
                    ).encode()
                )
        if final:
            return


def inventory():
    # Restrict previews to regular, non-hidden outputs at workspace root.
    entries = {}
    for p in Path(".").iterdir():
        if p.name.startswith(".") or p.suffix.lower() not in {
            ".txt",
            ".csv",
            ".md",
            ".png",
        }:
            continue
        try:
            st = p.lstat()
            if stat.S_ISREG(st.st_mode):
                entries[p.name] = (st.st_mtime_ns, st.st_size)
        except OSError:
            continue
    return entries


def previews(before, after):
    files = []
    budget = 400000
    for name in sorted(after, key=after.get, reverse=True):
        if before.get(name) == after[name]:
            continue
        try:
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd, "rb") as stream:
                if not stat.S_ISREG(os.fstat(fd).st_mode):
                    continue
                if name.lower().endswith(".png"):
                    data = stream.read(budget + 1)
                    if len(data) > budget or not data.startswith(b"\x89PNG\r\n\x1a\n"):
                        continue
                    budget -= len(data)
                    files.append(dict(path=name, png=base64.b64encode(data).decode()))
                else:
                    files.append(
                        dict(
                            path=name,
                            content=stream.read(48001).decode(errors="replace")[:12001],
                        )
                    )
        except OSError:
            continue
        if len(files) >= 8:
            break
    return files


def main():
    with tempfile.TemporaryDirectory() as folder:
        os.environ["CF_VIEW"] = folder + "/window.json"
        bridge = os.environ.pop("CF_PERSONAL", None)
        args = sys.argv[1:]
        fds = ()
        if bridge:
            prompt = json.loads(sys.stdin.buffer.readline()).encode()
            reply = os.dup(0)
            os.environ["CF_REPLY_FD"] = str(reply)
            fds = (reply,)
        command = configure(args, folder, os.environ)
        options = dict(
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
        )
        wm = subprocess.Popen(["openbox"], **options)
        viewer = subprocess.Popen(["python3", "/opt/cloudfolk/viewer.py"], **options)
        stop = threading.Event()
        thread = threading.Thread(target=screen, args=(stop,), daemon=True)
        thread.start()
        initial = seen = inventory()
        try:
            with subprocess.Popen(
                command,
                stdout=subprocess.PIPE,
                stdin=subprocess.PIPE if bridge else None,
                pass_fds=fds,
            ) as pi:
                if bridge:
                    os.close(reply)
                    pi.stdin.write(prompt)
                    pi.stdin.close()
                for line in pi.stdout:
                    emit(line)
                    if b'"tool_execution_end"' in line:
                        event = json.loads(line)
                        if event.get("type") == "tool_execution_end":
                            display_result(event, Path(os.environ["CF_VIEW"]))
                        now = inventory()
                        if now != seen:
                            event = dict(
                                type="workspace_files", files=previews(initial, now)
                            )
                            emit((json.dumps(event) + "\n").encode())
                            seen = now
                return pi.wait()
        finally:
            stop.set()
            thread.join(timeout=2)
            for child in [viewer, wm]:
                child.terminate()
                child.wait(timeout=3)


if __name__ == "__main__":
    sys.exit(main())
