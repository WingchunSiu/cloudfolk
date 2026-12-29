"""Opt-in live model smoke. Two short prompts, no tools, isolated Home."""

import os
import sys
from pathlib import Path
from uuid import uuid4

import modal

from computer import create, run

if __name__ == "__main__":
    name = "cf-pi-" + uuid4().hex[:12]
    model = os.getenv("CLOUDFOLK_MODEL", "openai/gpt-4.1-mini")
    secret = modal.Secret.from_name(
        os.getenv(
            "CLOUDFOLK_MODEL_SECRET", os.getenv("CLOUDFOLK_APP", "cloudfolk") + "-model"
        )
    )
    fake = "--fixture" in sys.argv
    marker = uuid4().hex[:12]
    with modal.App("cloudfolk-pi-test").run() as app:
        modal.Volume.objects.create(name, version=2)
        try:
            home = modal.Volume.from_name(name)
            for n, prompt in enumerate(
                [
                    f"Remember the code {marker}. Reply only OK.",
                    "Reply with only the code I asked you to remember.",
                ]
            ):
                box = create(app, name + str(n), home, lifetime=300)
                try:
                    if fake:
                        box.exec(
                            "python3", "-c", Path("fixture.py").read_text(), timeout=120
                        )
                        result = run(
                            box,
                            "test",
                            prompt,
                            "fixture",
                            None,
                            90,
                            tools=False,
                            base_url="http://127.0.0.1:18877/v1",
                        )
                    else:
                        result = run(
                            box,
                            "test",
                            prompt,
                            model,
                            secret,
                            90,
                            tools=False,
                            base_url=os.getenv("CLOUDFOLK_BASE_URL"),
                        )
                    print("Model reply received", flush=True)
                    if n and marker not in result:
                        raise RuntimeError("Native session recall failed")
                finally:
                    box.terminate(wait=True)
        finally:
            modal.Volume.objects.delete(name)
    print(
        "Fixture:" if fake else "Live:",
        "Pi recalled the marker after sandbox replacement",
    )
