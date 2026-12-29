"""Transient, token-protected Modal app. No real model credentials or production data."""

import os
import secrets
import time
from pathlib import Path
from uuid import uuid4

import httpx
import modal
from cryptography.fernet import Fernet


def smoke():
    marker = uuid4().hex[:12]
    name = "cf-web-" + uuid4().hex[:12]
    token = secrets.token_urlsafe(36)
    os.environ.pop("CLOUDFOLK_IMAGE", None)
    os.environ.pop("CLOUDFOLK_PUBLIC_URL", None)
    os.environ.update(
        CLOUDFOLK_APP=name,
        CLOUDFOLK_GOOGLE_OAUTH_SECRET=name + "-oauth",
        CLOUDFOLK_MODEL="fixture",
        CLOUDFOLK_MODEL_SECRET=name + "-model",
        CLOUDFOLK_BASE_URL="http://127.0.0.1:18877/v1",
    )
    import deploy

    modal.Secret.objects.create(name + "-access", {"CLOUDFOLK_TOKEN": token})
    try:
        modal.Secret.objects.create(
            name + "-google-key", {"CF_GOOGLE_KEY": Fernet.generate_key().decode()}
        )
        modal.Secret.objects.create(
            name + "-oauth",
            {
                "GOOGLE_CLIENT_ID": "fixture.apps.googleusercontent.com",
                "GOOGLE_CLIENT_SECRET": "not-a-real-client",
            },
        )
        modal.Secret.objects.create(name + "-model", {"CLOUDFOLK_API_KEY": "fixture"})
        with deploy.app.run() as app:
            try:
                print("Control", deploy.control.remote("view", {}))
                url = deploy.web.get_web_url()
                if not url:
                    raise RuntimeError("No transient Web URL")
                print("Checking Web Function")
                with httpx.Client(base_url=url, timeout=90) as client:
                    assert client.get("/api/state").status_code == 401
                    assert "Cloudfolk" in client.get("/").text
                    client.headers["Authorization"] = "Bearer " + token
                    assert (
                        client.get("/api/state").raise_for_status().json()["jobs"] == []
                    )

                    info = client.get("/api/state").raise_for_status().json()
                    assert (
                        info["googleRedirect"] == url.rstrip("/") + "/google/callback"
                    ), info["googleRedirect"]
                    assert (
                        "Cloudfolk"
                        in client.get("/google/callback").raise_for_status().text
                    )
                    auth = (
                        client.post(
                            "/api/google/start",
                            json={},
                        )
                        .raise_for_status()
                        .json()
                    )
                    assert (
                        auth["url"].startswith("https://accounts.google.com/")
                        and "not-a-real-client" not in auth["url"]
                    )
                    assert (
                        client.post(
                            "/api/google/finish",
                            json={"state": auth["state"], "code": ""},
                        ).status_code
                        == 409
                    )
                    print(
                        "Google callback and cancelled sign-in verified without a Google account."
                    )

                    def fresh():
                        client.post("/api/computer/" + str(uuid4())).raise_for_status()
                        for _ in range(80):
                            task = (
                                client.get("/api/state")
                                .raise_for_status()
                                .json()["jobs"][-1]
                            )
                            if task["status"] in ("done", "inspect"):
                                break
                            time.sleep(2)
                        print(task)
                        assert task["status"] == "done"
                        boxes = list(modal.Sandbox.list(app_id=app.app_id))
                        assert len(boxes) == 1
                        return boxes[0]

                    box = fresh()
                    box.exec(
                        "python3", "-c", Path("fixture.py").read_text(), timeout=240
                    )
                    data = dict(
                        id=str(uuid4()),
                        thread=str(uuid4()),
                        prompt=f"Remember the code {marker}",
                    )
                    for _ in range(2):
                        client.post("/api/messages", json=data).raise_for_status()
                    for _ in range(45):
                        jobs = (
                            client.get("/api/state").raise_for_status().json()["jobs"]
                        )
                        assert len(jobs) == 2
                        if jobs[-1]["status"] in ("done", "inspect"):
                            break
                        time.sleep(2)
                    print(jobs[-1])
                    assert jobs[-1].get("answer") == "OK"
                    print(
                        "Authenticated Modal web → journal → worker → Pi fixture passed."
                    )
                    replacement = fresh()
                    assert replacement.object_id != box.object_id
                    assert (
                        replacement.exec(
                            "test",
                            "-s",
                            "/home/agent/sessions/" + data["thread"] + ".jsonl",
                        ).wait()
                        == 0
                    )
                    print("Web rebuild retained session file")
                    replacement.exec(
                        "python3", "-c", Path("fixture.py").read_text(), timeout=120
                    )
                    rule = dict(
                        id=str(uuid4()),
                        thread=data["thread"],
                        at=int(time.time()),
                        prompt="Recall the code",
                    )
                    client.post("/api/schedules", json=rule).raise_for_status()
                    deploy.sweep.remote()
                    deploy.sweep.remote()
                    for _ in range(40):
                        jobs = (
                            client.get("/api/state").raise_for_status().json()["jobs"]
                        )
                        if len(jobs) > 3 and jobs[-1]["status"] in ("done", "inspect"):
                            break
                        time.sleep(2)
                    assert len(jobs) == 4 and jobs[-1].get("answer") == marker, jobs[-1]
                    print("Scheduled turn used the original thread after replacement.")
            finally:
                for sb in modal.Sandbox.list(app_id=app.app_id):
                    sb.terminate(wait=True)
    finally:
        for suffix in ("-home", "-control"):
            modal.Volume.objects.delete(name + suffix, allow_missing=True)
        for suffix in ("-access", "-model", "-google-key", "-oauth"):
            modal.Secret.objects.delete(name + suffix, allow_missing=True)


if __name__ == "__main__":
    smoke()
