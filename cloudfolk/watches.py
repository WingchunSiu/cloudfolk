"""One serialized writer commits observations and Main chat notifications together."""

from uuid import uuid4

MAIN = "00000000-0000-4000-8000-000000000001"
INTERVAL = 900


def public(rule):
    return {k: v for k, v in rule.items() if k not in ("snapshot", "lease")}


def watches(state, action, body, now, limit, conflict):
    rules = state.setdefault("watches", [])
    jobs = state["jobs"]
    if action == "inbox_read":
        for job in jobs:
            if job.get("notification") and job["id"] in body["ids"]:
                job["read"] = True
        return True
    if action == "due":
        return [
            r["id"] for r in rules if r["next"] <= now and r.get("leaseUntil", 0) <= now
        ]
    rule = next((r for r in rules if r["id"] == body["id"]), None)
    if action == "watch":
        if rule:
            if any(rule[k] != v for k, v in body.items()):
                raise conflict("This watch ID already exists.")
            return public(rule)
        if len(rules) >= 12:
            raise conflict("Remove a watch first. Up to 12 watches are supported.")
        rule = dict(**body, next=now, created=now)
        rules.append(rule)
        return public(rule)
    if action == "unwatch":
        if rule:
            rules.remove(rule)
        return True
    if not rule:
        return None
    if action == "reserve":
        if rule.get("leaseUntil", 0) > now or (
            not body.get("manual") and rule["next"] > now
        ):
            return None
        rule.update(lease=str(uuid4()), leaseUntil=now + 150)
        return dict(rule)
    if (
        action != "observe"
        or not body.get("lease")
        or rule.get("lease") != body["lease"]
    ):
        return None
    del rule["lease"]
    del rule["leaseUntil"]
    rule["next"] = now + INTERVAL
    if body.get("error"):
        rule["error"] = body["error"]
        return public(rule)
    data = body["items"]
    previous = rule.get("snapshot")
    current = {item["id"]: item["version"] for item in data}
    changed = []
    source = rule["source"]
    if previous is not None:
        changed = [item for item in data if previous.get(item["id"]) != item["version"]]
        if source == "calendar":
            # Ignore normal expiry of past events. A bounded result can omit events.
            missing = [
                i for i in previous if i not in current and previous[i]["end"] > now
            ]
            if missing and len(data) < 20:
                changed.append(
                    {
                        "title": f"{len(missing)} upcoming event(s) no longer match.",
                        "detail": "",
                    }
                )
    if changed:
        if len(jobs) >= limit:
            rule["error"] = "Chat journal full. Changes have not been acknowledged."
            return public(rule)
        title = {
            "web": "Page changed",
            "gmail": "New matching mail",
            "replies": "New Gmail reply",
            "calendar": "Calendar update",
            "sample": "Sample update",
        }[source]
        detail = "\n\n".join(
            (x["title"] + "\n" + x["detail"]).strip() for x in changed[:5]
        )
        if len(changed) > 5:
            detail += f"\n+ {len(changed) - 5} more"
        jobs.append(
            dict(
                id=str(uuid4()),
                thread=MAIN,
                prompt=title,
                answer=detail,
                notification=source,
                watch=rule["id"],
                read=False,
                status="done",
                created=now,
                finished=now,
            )
        )
    if source == "replies" and previous:
        current = {**previous, **current}
    if source == "gmail" and previous:
        # Keep recent IDs even if an older message moves back into the visible window.
        current = dict(list(({**previous, **current}).items())[-200:])
    rule.update(snapshot=current, checked=now, count=len(data))
    rule.pop("error", None)
    return public(rule)


def check(control, fetch, key, manual=False):
    rule = control("reserve", dict(id=key, manual=manual))
    if not rule:
        return None
    result = dict(id=key, lease=rule["lease"])
    try:
        result["items"] = fetch(rule["source"], rule["query"], rule["url"])
    except Exception as exc:
        from cloudfolk.sources import SourceError

        result["error"] = (
            str(exc)
            if isinstance(exc, SourceError)
            else "Check failed. Previous results retained."
        )
    return control("observe", result)
