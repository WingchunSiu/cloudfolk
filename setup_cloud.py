"""First deployment helper. Prompts for new secrets without echoing them."""

import os
import re
import secrets
import subprocess
import sys
from getpass import getpass
from pathlib import Path
from urllib.parse import urlsplit

import modal
from cryptography.fernet import Fernet


def exists(name):
    try:
        modal.Secret.from_name(name).hydrate()
        return True
    except modal.exception.NotFoundError:
        return False


def setup():
    name = os.getenv("CLOUDFOLK_APP", "cloudfolk")
    if not re.fullmatch("[a-z][a-z0-9-]{0,42}", name):
        raise SystemExit(
            "Use a lowercase app name of at most 43 letters, digits and hyphens."
        )
    endpoint = os.getenv("CLOUDFOLK_BASE_URL")
    if endpoint:
        url = urlsplit(endpoint)
        if (
            url.scheme != "https"
            or not url.hostname
            or url.username
            or url.password
            or url.query
            or url.fragment
        ):
            raise SystemExit(
                "Use the HTTPS API base URL without embedded credentials or query parameters."
            )
        if not os.getenv("CLOUDFOLK_MODEL"):
            raise SystemExit("Set CLOUDFOLK_MODEL to the endpoint's model ID.")
    subprocess.run(["pnpm", "build"], check=True)
    model = os.getenv("CLOUDFOLK_MODEL_SECRET", name + "-model")
    if not exists(model):
        if os.getenv("CLOUDFOLK_IMAGE") or os.getenv("CLOUDFOLK_MODEL_SECRET"):
            raise SystemExit(f"Create the named Modal Secret {model} first.")
        key = "CLOUDFOLK_API_KEY" if endpoint else "OPENAI_API_KEY"
        value = getpass(f"New {model} secret · {key} (hidden): ").strip()
        if not value:
            raise SystemExit("No key supplied.")
        modal.Secret.objects.create(model, {key: value})
    if not exists(name + "-google-key"):
        modal.Secret.objects.create(
            name + "-google-key", {"CF_GOOGLE_KEY": Fernet.generate_key().decode()}
        )
    access = name + "-access"
    path = Path(".local") / (access + ".txt")
    if not exists(access):
        path.parent.mkdir(exist_ok=True, mode=0o700)
        token = secrets.token_urlsafe(36)
        with os.fdopen(
            os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w"
        ) as f:
            f.write(token + "\n")
        modal.Secret.objects.create(access, {"CLOUDFOLK_TOKEN": token})
    if path.exists():
        print(f"Your browser sign-in token is in {path.resolve()}. Keep it private.")
    else:
        print(f"Sign in with the token from your existing {access} secret.")
    subprocess.run([sys.executable, "-m", "modal", "deploy", "deploy.py"], check=True)


if __name__ == "__main__":
    setup()
