"""Workspace access for the serialized control writer. Never follow guest links."""

import base64
import binascii
import hashlib
import json
import os
import stat
from contextlib import ExitStack
from secrets import token_hex

from cloudfolk.ledger import Conflict

LIMIT = 1024 * 1024
MAX_ENTRIES = 500
DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW


def valid(name):
    return (
        bool(name)
        and not name.startswith(".")
        and "/" not in name
        and "\\" not in name
        and name.isprintable()
        and len(name.encode("utf-8", "replace")) <= 255
    )


def open_dir(stack, parent, name, create=False):
    if create:
        try:
            os.mkdir(name, 0o755, dir_fd=parent)
        except FileExistsError:
            pass
    fd = os.open(name, DIRECTORY, dir_fd=parent)
    stack.callback(os.close, fd)
    return fd


def listing(folder):
    entries = []
    truncated = False
    with os.scandir(folder) as it:
        for entry in it:
            if not valid(entry.name):
                continue
            try:
                info = entry.stat(follow_symlinks=False)
            except FileNotFoundError:
                continue
            directory = stat.S_ISDIR(info.st_mode)
            if not directory and not (
                stat.S_ISREG(info.st_mode) and info.st_nlink == 1
            ):
                continue
            if len(entries) >= MAX_ENTRIES:
                truncated = True
                break
            entries.append(dict(name=entry.name, folder=directory, size=info.st_size))
    entries.sort(key=lambda e: (not e["folder"], e["name"].casefold()))
    return dict(entries=entries, truncated=truncated)


def load(folder, name, limit=LIMIT):
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=folder)
    except FileNotFoundError:
        return None, None
    with os.fdopen(fd, "rb") as f:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise Conflict("Only regular workspace files are supported.")
        data = f.read(limit + 1)
        if len(data) > limit:
            raise Conflict(f"File exceeds {limit // LIMIT} MiB.")
        return data, info.st_mode & 0o777


def version(data):
    return None if data is None else hashlib.sha256(data).hexdigest()


def replace(folder, name, data, mode):
    tmp = ".save-" + token_hex(16)
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=folder)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            if mode is not None:
                os.fchmod(fd, mode)
        os.replace(tmp, name, src_dir_fd=folder, dst_dir_fd=folder)
    except BaseException:
        os.unlink(tmp, dir_fd=folder)
        raise


def current_job(root, writer):
    journal = root / "state.json"
    state = json.loads(journal.read_text()) if journal.exists() else {}
    active = next(
        (j for j in state.get("jobs", []) if j["status"] in ("running", "inspect")),
        None,
    )
    if writer is not None:
        if not active or active["status"] != "running" or active["id"] != writer:
            raise Conflict("This turn is no longer current.")
    elif active:
        raise Conflict(
            "Workspace busy. Your draft is intact. Retry after the turn is resolved."
        )
    return state.get("box"), active


def session(root, home, action, body, reload, commit):
    """Only the active Function can checkpoint its own thread. Import old Pi JSONL once."""
    _, job = current_job(root, body["id"])
    name = job["thread"] + ".jsonl"
    if not valid(name):
        raise Conflict("Invalid thread.")
    target = root / "sessions" / name
    if action == "session_save":
        target.parent.mkdir(exist_ok=True)
        tmp = target.with_suffix(".next")
        tmp.write_bytes(body["data"])
        os.replace(tmp, target)
        commit()
        return
    if target.exists():
        return target.read_bytes()
    reload()
    try:
        with ExitStack() as stack:
            folder = open_dir(stack, None, home.resolve(strict=True))
            sessions = open_dir(stack, folder, "sessions")
            data, _ = load(sessions, name, limit=64 * 1024 * 1024)
            return data
    except FileNotFoundError:
        return None


def operate(root, action, body, home, *, pause, reload, commit, writer=None):
    """Run inside the same serialized control function as claim, bind and complete."""
    path = body["path"]
    parts = path.split("/") if path else []
    if (
        len(parts) > 20
        or not all(map(valid, parts))
        or (not parts and action != "files_list")
    ):
        raise Conflict("Use a relative path without hidden folders or files.")
    writing = action == "files_save"
    if writing:
        try:
            payload = base64.b64decode(body["data"], validate=True)
        except (ValueError, binascii.Error) as exc:
            raise Conflict("Invalid file data.") from exc
        if len(payload) > LIMIT:
            raise Conflict("Files can save up to 1 MiB.")
        box, _ = current_job(root, writer)
        # A warm container may have a stale mount or background processes.
        # Pausing an already paused Sandbox is a no-op. Never exec on this path.
        if box:
            pause(box)
    reload()
    try:
        with ExitStack() as stack:
            # Modal exposes its configured mount point via a symlink. Only resolve that trusted root.
            folder = open_dir(stack, None, home.resolve(strict=True))
            create = writing and body["revision"] is None
            folder = open_dir(stack, folder, "workspace", create)
            for part in parts if action == "files_list" else parts[:-1]:
                folder = open_dir(stack, folder, part, create)
            if action == "files_list":
                return listing(folder)
            name = parts[-1]
            current, mode = load(folder, name)
            revision = version(current)
            if not writing:
                if current is None:
                    raise Conflict("File missing. Refresh the folder.")
                return dict(revision=revision, data=base64.b64encode(current).decode())
            if revision != body["revision"]:
                raise Conflict(
                    "File changed. Review the latest version or save a copy."
                )
            replace(folder, name, payload, mode)
        commit()
        return dict(revision=version(payload))
    except FileNotFoundError as exc:
        if action == "files_list" and not parts:
            return dict(entries=[], truncated=False)
        raise Conflict("Path missing. Refresh the folder.") from exc
    except OSError as exc:
        raise Conflict("Workspace unavailable. Check the path and refresh.") from exc
