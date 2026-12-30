"""Transient, token-protected Modal app. No real model credentials or production data."""

import base64
import os
import secrets
import time
from unittest.mock import patch
from uuid import uuid4

import httpx
import modal
from cryptography.fernet import Fernet


def check_files(client, box):
    from smoke.state import require_paused, shell

    file = {"path": "travel/return.txt"}

    def save(text, revision):
        return client.post(
            "/api/files/save",
            json={
                **file,
                "data": base64.b64encode(text.encode()).decode(),
                "revision": revision,
            },
        )

    with patch.dict(os.environ, MODAL_SANDBOX_EXPLICIT_RESUME="1"):
        box._experimental_pause(wait=True)
        require_paused(box)
        one = save("Saturday", None).raise_for_status().json()
        files = (
            client.post("/api/files/list", json={"path": "travel"})
            .raise_for_status()
            .json()
        )
        assert files["entries"][0]["name"] == "return.txt"
        read = client.post("/api/files/read", json=file).raise_for_status().json()
        assert read["revision"] == one["revision"]
        assert base64.b64decode(read["data"]) == b"Saturday"
        two = save("Sunday", one["revision"]).raise_for_status().json()
        assert save("stale", one["revision"]).status_code == 409
        require_paused(box)
        print("Paused create/list/read/update and stale-write rejection passed.")
        box._experimental_resume()
        path = "/home/agent/workspace/travel/return.txt"
        assert shell(box, "cat " + path) == "Sunday"
        shell(box, f"echo Monday > {path}; sync /home/agent")
        assert save("stale", two["revision"]).status_code == 409
        require_paused(box)
        read = client.post("/api/files/read", json=file).raise_for_status().json()
        assert base64.b64decode(read["data"]) == b"Monday\n"
        print("Warm Sandbox changes retained on save conflict.")
        box._experimental_resume()


def smoke(model_url, model_token):
    from smoke.state import require_paused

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
        CLOUDFOLK_BASE_URL=model_url + "/v1",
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
        modal.Secret.objects.create(name + "-model", {"CLOUDFOLK_API_KEY": model_token})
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

                    thread = str(uuid4())

                    def send(prompt, expected, duplicate=False):
                        data = dict(id=str(uuid4()), thread=thread, prompt=prompt)
                        for _ in range(2 if duplicate else 1):
                            client.post("/api/messages", json=data).raise_for_status()
                        for _ in range(90):
                            jobs = (
                                client.get("/api/state")
                                .raise_for_status()
                                .json()["jobs"]
                            )
                            matches = [j for j in jobs if j["id"] == data["id"]]
                            assert len(matches) == 1
                            task = matches[0]
                            if task["status"] in ("done", "inspect"):
                                break
                            time.sleep(2)
                        trace = (
                            client.get("/api/activity/" + data["id"])
                            .raise_for_status()
                            .json()
                        )
                        print(
                            prompt,
                            task.get("answer"),
                            task.get("error"),
                            [(a["tool"], a["status"]) for a in trace["actions"]],
                        )
                        assert task.get("answer") == expected, task
                        assert task["sandboxUsed"] == any(
                            a["tool"] == "bash" for a in trace["actions"]
                        )
                        assert all(a["status"] == "done" for a in trace["actions"])
                        return trace

                    send(f"Remember the code {marker}", "OK", duplicate=True)
                    trace = send("Workspace roundtrip", "second")
                    assert (
                        trace["count"] == 4 and trace["files"][0]["content"] == "second"
                    )
                    send("List watches", '{"watches":[]}')
                    assert not list(modal.Sandbox.list(app_id=app.app_id))
                    print("Chat, workspace and personal tools created no Sandbox.")
                    trace = send("Shell roundtrip", "third")
                    assert trace["frame"]
                    boxes = list(modal.Sandbox.list(app_id=app.app_id))
                    assert len(boxes) == 1
                    box = boxes[0]
                    with patch.dict(os.environ, MODAL_SANDBOX_EXPLICIT_RESUME="1"):
                        box._experimental_pause(wait=True)
                        send("Paused edit", "fourth")
                        send("Recall the code", marker)
                        require_paused(box)
                        print("Edits and recall left the Sandbox paused.")
                    send("Resume shell", "fourth")
                    check_files(client, box)
                    replacement = fresh()
                    assert replacement.object_id != box.object_id
                    send("Resume shell", "fourth")
                    count = len(
                        client.get("/api/state").raise_for_status().json()["jobs"]
                    )
                    rule = dict(
                        id=str(uuid4()),
                        thread=thread,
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
                        if len(jobs) > count and jobs[-1]["status"] in (
                            "done",
                            "inspect",
                        ):
                            break
                        time.sleep(2)
                    assert (
                        len(jobs) == count + 1 and jobs[-1].get("answer") == marker
                    ), jobs[-1]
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
    token = secrets.token_urlsafe(36)
    fixture_app = modal.App("cf-fixture-" + uuid4().hex[:10])

    @fixture_app.function(
        image=modal.Image.debian_slim().add_local_python_source("smoke.fixture"),
        secrets=[modal.Secret.from_dict({"FIXTURE_TOKEN": token})],
        serialized=True,
    )
    @modal.web_server(18877)
    def serve():
        import threading

        from smoke.fixture import HTTPServer, Reply

        server = HTTPServer(("0.0.0.0", 18877), Reply)
        threading.Thread(target=server.serve_forever, daemon=True).start()

    with fixture_app.run():
        smoke(serve.get_web_url().rstrip("/"), token)
