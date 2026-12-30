"""Per-owner web OAuth. Only trusted Modal Functions can decrypt a grant."""

import base64
import hashlib
import json
import os
import secrets
from urllib.parse import urlencode
from uuid import UUID

import httpx
from cryptography.fernet import Fernet
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field

from cloudfolk.sources import SourceError

SCOPES = (
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/calendar.events.readonly",
)
TOKEN = "https://oauth2.googleapis.com/token"


class Connect(BaseModel):
    model_config = ConfigDict(extra="forbid")
    job: UUID | None = None


class Callback(BaseModel):
    state: str = Field(min_length=30, max_length=128, pattern="^[A-Za-z0-9_-]+$")
    code: str = Field(max_length=2048)


def cipher():
    return Fernet(os.environ["CF_GOOGLE_KEY"].encode())


def client_config():
    client_id = os.getenv("GOOGLE_CLIENT_ID", "").strip()
    secret = os.getenv("GOOGLE_CLIENT_SECRET", "").strip()
    if not client_id.endswith(".apps.googleusercontent.com") or not secret:
        return None
    return {"client_id": client_id, "client_secret": secret}


def decrypt(encrypted):
    if not encrypted:
        raise SourceError("Connect Google to continue.")
    return json.loads(cipher().decrypt(encrypted.encode()))


def open_grant(encrypted):
    data = decrypt(encrypted)
    client = client_config()
    if not client or client["client_id"] != data.get("client_id"):
        raise SourceError("Google is unavailable in this workspace.")
    return {**client, "refresh_token": data["refresh_token"]}


def manage(root, op, body, now, commit):
    path = root / "google.enc"
    data = decrypt(path.read_text()) if path.exists() else {}
    client = client_config()
    data.pop("client_secret", None)
    matches = bool(client and client["client_id"] == data.get("client_id"))

    def save():
        root.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".next")
        tmp.write_bytes(cipher().encrypt(json.dumps(data).encode()))
        os.replace(tmp, path)
        commit()

    if op == "expired":
        if path.exists() and path.read_text() == body["grant"]:
            data.pop("refresh_token", None)
            save()
        return True
    if op == "status":
        return {
            "configured": bool(client),
            "account": data.get("account"),
            "connected": matches and bool(data.get("refresh_token")),
        }
    if op == "grant":
        return path.read_text() if matches and data.get("refresh_token") else None
    if op == "begin":
        if not client:
            raise SourceError("Google is unavailable in this workspace.")
        if matches and data.get("refresh_token"):
            raise SourceError(
                "Disconnect the existing account before changing accounts."
            )
        if not matches:
            data.pop("refresh_token", None)
        data["client_id"] = client["client_id"]
        verifier = secrets.token_urlsafe(48)
        challenge = (
            base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
            .rstrip(b"=")
            .decode()
        )
        state = secrets.token_urlsafe(32)
        data["pending"] = dict(
            state=state,
            expires=now + 600,
            verifier=verifier,
            redirect=body["redirect"],
            job=body.get("job"),
        )
        save()
        return {
            "url": "https://accounts.google.com/o/oauth2/v2/auth?"
            + urlencode(
                dict(
                    client_id=data["client_id"],
                    redirect_uri=body["redirect"],
                    response_type="code",
                    access_type="offline",
                    prompt="consent",
                    scope=" ".join(SCOPES),
                    state=state,
                    code_challenge=challenge,
                    code_challenge_method="S256",
                )
            ),
            "state": state,
        }
    if op == "finish":
        if not client or not matches:
            raise SourceError("Google configuration changed. Please reconnect.")
        pending = data.get("pending")
        if (
            not pending
            or pending["expires"] <= now
            or not secrets.compare_digest(pending["state"], body["state"])
        ):
            raise SourceError(
                "This sign-in expired or was already used. Connect again."
            )
        del data["pending"]
        save()
        if not body["code"]:
            raise SourceError("Google access was cancelled. No account was connected.")
        try:
            response = httpx.post(
                TOKEN,
                data=dict(
                    client_id=data["client_id"],
                    client_secret=client["client_secret"],
                    grant_type="authorization_code",
                    code=body["code"],
                    redirect_uri=pending["redirect"],
                    code_verifier=pending["verifier"],
                ),
                timeout=8,
            )
            response.raise_for_status()
            tokens = response.json()
            if set(tokens.get("scope", "").split()) != set(SCOPES) or not tokens.get(
                "refresh_token"
            ):
                raise SourceError(
                    "Grant both read-only permissions with a dedicated Google client."
                )
            profile = httpx.get(
                "https://gmail.googleapis.com/gmail/v1/users/me/profile",
                params={"fields": "emailAddress"},
                headers={"Authorization": "Bearer " + tokens["access_token"]},
                timeout=8,
            )
            profile.raise_for_status()
            account = profile.json()["emailAddress"]
            if data.get("account") and data["account"] != account:
                raise SourceError(
                    "Reconnect the original account or disconnect it before switching accounts."
                )
            data["account"] = account
        except (ValueError, KeyError, httpx.HTTPError):
            raise SourceError(
                "Google could not complete sign-in. Check the OAuth client and redirect URI."
            ) from None
        data["refresh_token"] = tokens["refresh_token"]
        save()
        return {"job": pending["job"]}
    if op == "disconnect":
        token = data.pop("refresh_token", None)
        data.pop("account", None)
        data.pop("pending", None)
        save()
        if token:
            try:
                httpx.post(
                    "https://oauth2.googleapis.com/revoke",
                    data={"token": token},
                    timeout=8,
                ).raise_for_status()
            except httpx.HTTPError:
                return {"revoked": False}
        return {"revoked": True}
    raise SourceError("Unknown Google operation.")


def routes(app, auth, change, redirect, dispatch):
    @app.post("/api/google/start", dependencies=auth)
    def start(body: Connect):
        return change(
            "google_begin", dict(**body.model_dump(mode="json"), redirect=redirect)
        )

    @app.post("/api/google/finish", dependencies=auth)
    def finish(body: Callback):
        result = change("google_finish", body.model_dump())
        if result.get("job"):
            resumed = change("resume_google", {"id": result["job"]})
            if resumed:
                dispatch()
        return {"connected": True}

    @app.post("/api/google/resume/{job}", dependencies=auth)
    def resume(job: UUID):
        if not change("google_status", {})["connected"]:
            raise HTTPException(409, "Connect Google before resuming.")
        if change("resume_google", {"id": str(job)}):
            dispatch()
        return True

    @app.delete("/api/google", dependencies=auth)
    def disconnect():
        return change("google_disconnect", {})
