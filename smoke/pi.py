"""Opt-in test for hosted Pi and an isolated custom-image CLI contract."""

import os
import sys
from uuid import uuid4

import modal

from cloudfolk.computer import create, run_custom


def custom_smoke():
    name = "cf-custom-" + uuid4().hex[:12]
    image = modal.Image.debian_slim(python_version="3.11").run_commands(
        """printf '%s\\n' '#!/bin/sh' 'set -eu' 'test "$FIXTURE" = custom' 'cat > "$HOME/workspace/$CLOUDFOLK_THREAD"' 'cat "$HOME/workspace/$CLOUDFOLK_THREAD"' > /usr/local/bin/cloudfolk-agent && chmod +x /usr/local/bin/cloudfolk-agent"""
    )
    with modal.App(name).run() as app:
        modal.Volume.objects.create(name, version=2)
        try:
            box = create(app, name, modal.Volume.from_name(name), image, lifetime=300)
            try:
                secret = modal.Secret.from_dict({"FIXTURE": "custom"})
                result = run_custom(box, "thread", "hello", secret, 60, ["test memory"])
                assert "test memory" in result and result.endswith("hello")
                assert (
                    box.exec("test", "-s", "/home/agent/workspace/thread").wait() == 0
                )
            finally:
                box.terminate(wait=True)
        finally:
            modal.Volume.objects.delete(name)
    print("Custom Sandbox CLI accepted prompt, memory, scoped Secret and thread.")


def check(fake):
    os.environ.pop("CLOUDFOLK_IMAGE", None)
    from deploy import BASE_URL, MODEL, MODEL_SECRET, worker_image

    app = modal.App("cf-harness-" + uuid4().hex[:12])
    secret = (
        modal.Secret.from_dict({"CLOUDFOLK_API_KEY": "test"})
        if fake
        else modal.Secret.from_name(MODEL_SECRET)
    )
    image = (
        worker_image.add_local_python_source("smoke.fixture") if fake else worker_image
    )

    @app.function(
        image=image, secrets=[secret], serialized=True, timeout=180, retries=0
    )
    def invoke(previous, prompt, model, endpoint):
        import threading
        from contextlib import ExitStack

        from cloudfolk import harness

        def control(action, body):
            nonlocal previous
            if action == "session_load":
                return previous
            if action == "session_save":
                previous = body["data"]
            else:
                raise AssertionError(action)

        def forbidden(*args):
            raise AssertionError("Unexpected tool")

        with ExitStack() as stack:
            if fake:
                from smoke.fixture import HTTPServer, Reply

                server = stack.enter_context(HTTPServer(("127.0.0.1", 0), Reply))
                threading.Thread(target=server.serve_forever, daemon=True).start()
                stack.callback(server.shutdown)
                endpoint = f"http://127.0.0.1:{server.server_port}/v1"
                model = "fixture"
            answer = harness.run(
                control,
                "test",
                prompt,
                model,
                endpoint,
                forbidden,
                forbidden,
                None,
                None,
            )
            return previous, answer

    marker = uuid4().hex[:12]
    with app.run():
        previous, _ = invoke.remote(
            None,
            f"Remember the code {marker} in this chat only. Use no tools. Reply only OK.",
            MODEL,
            BASE_URL,
        )
        _, result = invoke.remote(
            previous,
            "No tools. Reply only with the code from my last message.",
            MODEL,
            BASE_URL,
        )
        assert marker in result and not list(modal.Sandbox.list(app_id=app.app_id))
    print(
        "Fixture:" if fake else "Live:",
        "Pi recalled the marker across two Function calls without a Sandbox.",
    )


if __name__ == "__main__":
    if "--custom" in sys.argv:
        custom_smoke()
    else:
        check("--fixture" in sys.argv)
