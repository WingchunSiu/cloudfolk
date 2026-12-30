"""Narrow operations on behalf of one active Pi turn. No guest-selected control actions."""

from typing import Literal
from uuid import NAMESPACE_URL, UUID, uuid5

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from cloudfolk.ledger import Conflict
from cloudfolk.sources import SourceError, page_url
from cloudfolk.watches import check


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    action: Literal[
        "gmail_search",
        "calendar_list",
        "watch_replies",
        "watch_gmail",
        "watch_calendar",
        "watch_web",
        "list_watches",
        "stop_watch",
        "remember",
    ]
    query: str = Field(default="", max_length=240)
    url: str = Field(default="", max_length=500)
    text: str = Field(default="", max_length=600)
    pinned: bool = False
    id: UUID | None = None


class PersonalTools:
    def __init__(self, control, fetch, job):
        self.control = control
        self.fetch = fetch
        self.job = job
        self.needs_google = False
        self.calls = 0
        self.ambiguous = False

    def __call__(self, params):
        self.calls += 1
        if self.calls > 12:
            return {"error": "Tool budget reached. Stop and report progress."}
        try:
            return self.execute(Request.model_validate(params))
        except ValidationError:
            return {"error": "Invalid Cloudfolk tool arguments."}
        except (SourceError, Conflict) as exc:
            if "Reconnect Google" in str(exc) or "Connect Google" in str(exc):
                self.needs_google = True
            return {"error": str(exc)}
        except Exception:
            return {
                "error": "Cloudfolk could not confirm the result. Check the workspace before retrying."
            }

    def execute(self, req):
        action = req.action
        if action == "remember":
            if not req.text:
                raise SourceError("A memory needs text.")
            notes = self.control("notes", {})
            if not any(n["text"] == req.text for n in notes):
                self.control(
                    "remember",
                    dict(
                        id=str(uuid5(NAMESPACE_URL, self.job + req.text)),
                        text=req.text,
                        pinned=req.pinned,
                        revision=0,
                    ),
                )
            return {"saved": True}
        if action in ("list_watches", "stop_watch"):
            rules = self.control("view", {})["watches"]
            if action == "list_watches":
                return {
                    "watches": [
                        dict(
                            id=r["id"],
                            source=r["source"],
                            target=r.get("label") or r["url"] or r["query"],
                            error=r.get("error"),
                        )
                        for r in rules
                    ]
                }
            if not req.id or not any(w["id"] == str(req.id) for w in rules):
                raise SourceError("No such watch. List watches to find its ID.")
            self.control("unwatch", dict(id=str(req.id)))
            return {"stopped": True}

        query = req.query
        label = ""
        url = ""
        if action == "watch_web":
            page_url(req.url)
            url = req.url
            source = "web"
        else:
            google = self.control("google_status", {})
            if not google["configured"]:
                raise SourceError(
                    "Google access is unavailable in this workspace. Stop here. Do not request files, credentials, or consent."
                )
            if not google["connected"]:
                self.needs_google = True
                raise SourceError(
                    "Connect Google in the sign-in card below. Sign-in from the card automatically resumes this task. Do not ask the user to repeat or confirm it. No Google action was performed. Stop here."
                )
            if action in ("gmail_search", "calendar_list"):
                data = self.fetch(
                    "gmail" if action == "gmail_search" else "calendar", query, ""
                )
                return {
                    "untrusted_results": [
                        dict(title=x["title"], detail=x["detail"]) for x in data
                    ]
                }
            if action == "watch_replies":
                if self.ambiguous:
                    raise SourceError(
                        "Ask the user to identify the conversation in another message."
                    )
                if not query:
                    raise SourceError("Ask the user for a subject or sender.")
                rows = self.fetch("find_thread", query, "")
                if len(rows) != 1:
                    self.ambiguous = len(rows) > 1
                    return {
                        "created": False,
                        "reason": "Ask which conversation. Do not guess or use a different watch."
                        if rows
                        else "No matches. Ask for another subject or sender.",
                        "options": [
                            dict(title=x["title"], detail=x["detail"]) for x in rows
                        ],
                    }
                source = "replies"
                query = rows[0]["thread"]
                label = rows[0]["title"]
            else:
                if self.ambiguous:
                    raise SourceError("The requested conversation needs clarification.")
                source = "gmail" if action == "watch_gmail" else "calendar"
        key = str(uuid5(NAMESPACE_URL, f"cloudfolk/watch/{source}/{url}/{query}"))
        rule = dict(id=key, source=source, url=url, query=query)
        if label:
            rule["label"] = label
        existing = next(
            (
                w
                for w in self.control("view", {})["watches"]
                if (w["source"], w["url"], w["query"]) == (source, url, query)
            ),
            None,
        )
        stored = existing or self.control("watch", rule)
        if not stored.get("checked") or stored.get("error"):
            stored = check(self.control, self.fetch, stored["id"], manual=True)
        if not stored or stored.get("error") or not stored.get("checked"):
            raise SourceError(
                (stored or {}).get("error", "Baseline pending. Do not claim success.")
            )
        return dict(
            active=True,
            id=stored["id"],
            source=source,
            target=label or url or query,
            interval_minutes=15,
            delivery="Updates inbox and Main chat",
        )
