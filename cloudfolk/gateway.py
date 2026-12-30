"""HTTP boundary for both the deployed app and the offline preview."""

from hmac import compare_digest
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from cloudfolk.ledger import Conflict
from cloudfolk.sources import SourceError, page_url
from cloudfolk.watches import check
from cloudfolk.workspace_files import LIMIT


class FilePath(BaseModel):
    model_config = ConfigDict(extra="forbid")
    path: str = Field(max_length=1024)


class FileSave(FilePath):
    revision: str | None = Field(pattern="^[a-f0-9]{64}$")
    data: str = Field(max_length=4 * ((LIMIT + 2) // 3))


class Note(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    text: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=600)
    ]
    pinned: bool = False
    revision: int = Field(ge=0)


class Source(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: Literal["gmail", "calendar", "web", "sample"]
    query: Annotated[str, StringConstraints(strip_whitespace=True, max_length=240)] = ""
    url: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] = ""


class Watch(Source):
    id: UUID


class Message(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    thread: UUID
    prompt: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=8000)
    ]


class Schedule(Message):
    at: int
    daily: bool = False


def build(
    token,
    control,
    wake,
    *,
    demo=False,
    agent="Pi",
    web=Path(__file__).resolve().parents[1] / "web/dist",
    lifespan=None,
    fetch=None,
    google=False,
    redirect=None,
):
    if not demo and len(token) < 32:
        raise ValueError("Set CLOUDFOLK_TOKEN to at least 32 random characters")
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)

    def authorize(authorization: str = Header(default="")):
        if not demo and not compare_digest(
            authorization.encode(), f"Bearer {token}".encode()
        ):
            raise HTTPException(401, "Enter your Cloudfolk access token.")

    auth = [Depends(authorize)]

    def change(op, data):
        try:
            return control(op, data)
        except Conflict as exc:
            raise HTTPException(409, str(exc)) from exc

    def google_status():
        return (
            change("google_status", {})
            if redirect
            else dict(connected=google, configured=False)
        )

    @app.get("/api/state", dependencies=auth)
    def state():
        status = google_status()
        return {
            **change("view", {}),
            "demo": demo,
            "agent": agent,
            "google": status["connected"],
            "googleConfigured": status["configured"],
            "googleAccount": status.get("account"),
            "googleRedirect": redirect,
        }

    @app.post("/api/files/list", dependencies=auth)
    def files(folder: FilePath):
        return change("files_list", folder.model_dump())

    @app.post("/api/files/read", dependencies=auth)
    def file_read(file: FilePath):
        return change("files_read", file.model_dump())

    @app.post("/api/files/save", dependencies=auth)
    def file_save(file: FileSave):
        return change("files_save", file.model_dump())

    @app.get("/api/memory", dependencies=auth)
    def memory():
        return change("notes", {})

    @app.post("/api/memory", dependencies=auth)
    def save(note: Note):
        return change("remember", note.model_dump(mode="json"))

    @app.delete("/api/memory/{key}", dependencies=auth)
    def forget(key: UUID, revision: int):
        return change("forget", dict(id=str(key), revision=revision))

    @app.post("/api/inbox/read", dependencies=auth)
    def read(ids: list[UUID]):
        return change("inbox_read", {"ids": list(map(str, ids))})

    def validate(rule):
        if (
            not fetch
            or (demo and rule.source != "sample")
            or (not demo and rule.source == "sample")
        ):
            raise HTTPException(409, "Source unavailable in this workspace.")
        if rule.source == "web":
            try:
                page_url(rule.url)
            except SourceError as exc:
                raise HTTPException(422, str(exc)) from None
        elif rule.url:
            raise HTTPException(422, "Only public page watches use URLs.")
        elif rule.source != "sample" and not google_status()["connected"]:
            raise HTTPException(409, "Google access has not been configured.")

    @app.post("/api/sources", dependencies=auth)
    def preview(source: Source):
        validate(source)
        try:
            items = fetch(source.source, source.query, source.url)
        except SourceError as exc:
            raise HTTPException(502, str(exc)) from None
        return [dict(title=i["title"], detail=i["detail"]) for i in items]

    @app.post("/api/watches", dependencies=auth)
    def start(rule: Watch):
        validate(rule)
        stored = change("watch", rule.model_dump(mode="json"))
        if stored.get("checked") or stored.get("error"):
            return stored
        return check(change, fetch, str(rule.id)) or stored

    @app.post("/api/watches/{key}", dependencies=auth)
    def poll(key: UUID):
        result = check(change, fetch, str(key), manual=True)
        if result is None:
            raise HTTPException(409, "Watch was removed or is already being checked.")
        return result

    @app.delete("/api/watches/{key}", dependencies=auth)
    def stop(key: UUID):
        return change("unwatch", dict(id=str(key)))

    def dispatch():
        try:
            wake()
        except Exception as exc:
            # Intent is already durable. The scheduler can still drain the inbox.
            raise HTTPException(
                503,
                "Saved. Background dispatch delayed until the next scheduler check.",
            ) from exc

    @app.get("/api/activity/{key}", dependencies=auth)
    def activity(key: UUID):
        return change("activity", {"id": str(key)})

    @app.post("/api/messages", dependencies=auth, status_code=202)
    def send(message: Message):
        job = change("submit", message.model_dump(mode="json"))
        if job["status"] == "queued":
            dispatch()
        return job

    @app.post("/api/computer/{key}", dependencies=auth, status_code=202)
    def rebuild(key: UUID):
        if demo:
            raise HTTPException(409, "The local preview has no computer.")
        job = change(
            "submit",
            {
                "id": str(key),
                "thread": str(key),
                "operation": "rebuild",
                "prompt": "Set up a fresh computer",
            },
        )
        if job["status"] == "queued":
            dispatch()
        return job

    @app.post("/api/schedules", dependencies=auth, status_code=201)
    def schedule(rule: Schedule):
        return change("schedule", rule.model_dump(mode="json"))

    @app.delete("/api/schedules/{key}", dependencies=auth)
    def remove(key: UUID):
        return change("remove", {"id": str(key)})

    @app.post("/api/review/{key}", dependencies=auth)
    def resolve(key: UUID):
        change("resolve", {"id": str(key)})
        dispatch()
        return True

    if redirect:
        from fastapi.responses import FileResponse

        from cloudfolk.google_link import routes

        routes(app, auth, change, redirect, dispatch)

        @app.get("/google/callback")
        def callback():
            return FileResponse(
                web / "index.html",
                headers={"Referrer-Policy": "no-referrer", "Cache-Control": "no-store"},
            )

    app.mount("/", StaticFiles(directory=web, html=True))
    return app
