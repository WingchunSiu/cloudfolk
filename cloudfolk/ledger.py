"""Single-user control state. One serialized function owns the file on a private Volume."""

import json
import os
import time
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from cloudfolk.activity import trace_path
from cloudfolk.notes import edit, read_notes, recall
from cloudfolk.watches import public, watches

# Keep one bounded journal for this personal preview. Never silently evict open work.
MAX_JOBS = 1000
TURN_TIMEOUT = 6 * 3600


class Conflict(Exception):
    pass


def transact(root: Path, action: str, body: dict, *, commit=lambda: None, now=None):
    now = int(time.time()) if now is None else now
    if action.startswith("google_"):
        from cloudfolk.google_link import manage
        from cloudfolk.sources import SourceError

        try:
            if action == "google_disconnect":
                transact(root, "remove_google_watches", {}, commit=commit, now=now)
            return manage(root, action[7:], body, now, commit)
        except SourceError as exc:
            raise Conflict(str(exc)) from None
    if action == "notes":
        return read_notes(root)
    if action in ("remember", "forget"):
        return edit(root, action, body, now, commit, Conflict)
    if action == "activity":
        trace = trace_path(root, body["id"])
        return (
            json.loads(trace.read_text())
            if trace.exists()
            else {"count": 0, "actions": [], "files": [], "frame": None}
        )
    path = root / "state.json"
    state = (
        json.loads(path.read_text())
        if path.exists()
        else {"jobs": [], "routines": [], "box": None}
    )
    before = json.dumps(state)
    result = apply(state, action, body, now)
    if action == "claim" and result and not result.get("operation"):
        selected = recall(read_notes(root), result["prompt"])
        result["memory"] = [note["text"] for note in selected]
        next(j for j in state["jobs"] if j["id"] == result["id"])["memoryCount"] = len(
            selected
        )
    if action == "progress":
        trace = trace_path(root, body["id"])
        trace.parent.mkdir(exist_ok=True)
        scratch = trace.with_suffix(".next")
        scratch.write_text(json.dumps(body["trace"], ensure_ascii=False))
        os.replace(scratch, trace)
    if before != json.dumps(state) or action == "progress":
        root.mkdir(parents=True, exist_ok=True)
        tmp = root / "state.next"
        tmp.write_text(json.dumps(state, ensure_ascii=False))
        os.replace(tmp, path)
        commit()
    return result


def apply(state, action, body, now):
    jobs = state["jobs"]
    routines = state["routines"]
    active = next((j for j in jobs if j["status"] in ("running", "inspect")), None)
    if action in ("inbox_read", "watch", "unwatch", "due", "reserve", "observe"):
        return watches(state, action, body, now, MAX_JOBS, Conflict)
    if action == "remove_google_watches":
        state["watches"] = [
            w
            for w in state.get("watches", [])
            if w["source"] not in ("gmail", "calendar", "replies")
        ]
        return True
    if action == "resume_google":
        job = next(
            (j for j in jobs if j["id"] == body["id"] and j.get("needsGoogle")), None
        )
        if not job or job["status"] != "done":
            return False
        job.pop("needsGoogle")
        job.update(status="queued", resumeGoogle=True)
        for field in ("answer", "finished", "started"):
            job.pop(field, None)
        return True
    if action == "view":
        return {
            "jobs": jobs,
            "routines": routines,
            "hasHome": bool(state["box"]),
            "watches": [public(r) for r in state.get("watches", [])],
        }
    if action == "submit":
        previous = next((j for j in jobs if j["id"] == body["id"]), None)
        if previous:
            if previous.get("operation") != body.get("operation") or any(
                previous.get(k) != v for k, v in body.items()
            ):
                raise Conflict("This message ID already has different content.")
            return previous
        if body.get("operation") and (
            active or any(j["status"] == "queued" for j in jobs)
        ):
            raise Conflict(
                "Finish or review pending work before replacing the computer."
            )
        if len(jobs) >= MAX_JOBS:
            raise Conflict(
                "Preview journal full. Export it before starting a fresh deployment."
            )
        job = {**body, "status": "queued", "created": now}
        jobs.append(job)
        return job
    if action == "schedule":
        existing = next((r for r in routines if r["id"] == body["id"]), None)
        if existing:
            if (
                existing["at"] != body["at"]
                or existing["prompt"] != body["prompt"]
                or existing["daily"] != body["daily"]
                or existing["thread"] != body["thread"]
            ):
                raise Conflict("This schedule ID has already been used.")
            return existing
        if len(routines) >= 100 or not now - 60 <= body["at"] <= now + 366 * 86400:
            raise Conflict(
                "Choose a time within a year and keep fewer than 100 schedules."
            )
        rule = {**body, "next": body["at"]}
        routines.append(rule)
        return rule
    if action == "remove":
        state["routines"] = [r for r in routines if r["id"] != body["id"]]
        return True
    if action == "tick":
        if (
            active
            and active["status"] == "running"
            and now - active["started"] > TURN_TIMEOUT + 600
        ):
            active.update(
                status="inspect",
                error="Worker lost. Check for incomplete actions before continuing.",
            )
        for r in routines:
            due = r["next"]
            if due is None or due > now or len(jobs) >= MAX_JOBS:
                continue
            # Coalesce missed days. A delayed alarm must not produce a burst of actions.
            rid = str(uuid5(NAMESPACE_URL, f"cloudfolk/{r['id']}/{due}"))
            apply(
                state,
                "submit",
                dict(id=rid, thread=r["thread"], prompt=r["prompt"], schedule=r["id"]),
                now,
            )
            r["next"] = due + ((now - due) // 86400 + 1) * 86400 if r["daily"] else None
        return not active and any(j["status"] == "queued" for j in jobs)
    if action == "claim":
        if active:
            return None
        job = next((j for j in jobs if j["status"] == "queued"), None)
        if not job:
            return None
        job.update(status="running", started=now)
        if body.get("native"):
            job.setdefault("sandboxUsed", False)
        return dict(job, box=state["box"])
    if not active or active["id"] != body["id"]:
        raise Conflict("This turn is no longer current.")
    if action == "resolve" and active["status"] == "inspect":
        active.update(status="closed", finished=now)
        return True
    if active["status"] != "running":
        raise Conflict("Review the interrupted turn first.")
    if action == "bind":
        state["box"] = body["box"]
        if body["box"]:
            active["sandboxUsed"] = True
    elif action == "progress":
        trace = body["trace"]
        active.update(
            actionCount=trace["count"],
            revision=active.get("revision", 0) + 1,
            hasScreen=bool(trace["frame"]),
            fileCount=len(trace["files"]),
        )
    elif action == "complete":
        active.update(status="done", answer=body["answer"], finished=now)
        if body.get("needsGoogle"):
            active["needsGoogle"] = True
    elif action == "error":
        active.update(status="inspect", error=body["error"], finished=now)
    else:
        raise Conflict("Unknown operation.")
    return True
