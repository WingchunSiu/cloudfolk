# Cloudfolk

Run a personal agent in your own [Modal](https://modal.com) workspace. It can watch for an email reply, run a scheduled task, or pick up a conversation days later. Its files and conversations survive a Sandbox rebuild.

[Try locally](#quick-start) · [Deploy on Modal](docs/deployment.md) · [Bring your own agent](docs/deployment.md#bring-your-own-agent) · [Architecture and costs](https://michaelsiu.me/blog/personal-agent-on-modal)

![Cloudfolk with a chat draft and a Kyoto itinerary open in the workspace editor](docs/preview.png)

## Quick start

The local preview uses scripted replies and sample data. You can try chat, schedules and file editing without a Modal account or a model key. Files stay on your computer.

Install Node.js 24+, pnpm 11 and [uv](https://docs.astral.sh/uv/), then run these commands from a macOS or Linux terminal.

```sh
git clone https://github.com/WingchunSiu/cloudfolk.git
cd cloudfolk
pnpm install --frozen-lockfile
uv venv --python 3.11
source .venv/bin/activate
uv pip install -r requirements.txt
pnpm build
pnpm demo
```

Open [localhost:8186](http://127.0.0.1:8186). Save a note under **Computer → Files → New file**, start a new chat and reopen the note. To try a background task, create a sample watch in **Updates** and select **Simulate change**. The alert appears in **Main chat**.

For a fresh preview, point `CLOUDFOLK_DEMO_DIR` at an empty directory. The default `.local/` directory can also contain deployment tokens.

## Run a live agent

Follow the [deployment guide](docs/deployment.md) to connect a model and run `python setup_cloud.py`. The helper builds the UI, sets up Modal Secrets and deploys the app. Modal and model usage can incur charges.

The bundled agent runs in a Modal Function. It wakes the Sandbox for shell commands. You can inspect each turn in **Agent Computer**.

| Request | What runs |
| --- | --- |
| “Tell me when someone replies to this thread.” | After [Google authorization](docs/deployment.md#google-setup-for-deployment-owners), a scheduled Function checks Gmail every 15 minutes. |
| “Summarize my itinerary.” | The agent reads a workspace file and calls the model while the Sandbox sleeps. |
| “Plot this CSV with Python.” | The agent runs Python in the Sandbox and saves the chart in the workspace. |

After two idle minutes the Sandbox pauses. Installed packages survive a pause, while running processes stop. A rebuild replaces the root filesystem. Two separate Volumes retain synced files, sessions, schedules and memory. [Custom CLI agents](docs/deployment.md#bring-your-own-agent) run inside the Sandbox on every turn.

Cloudfolk is experimental and designed for one owner. Anyone with the app token can access your workspace. The agent can run commands and reach the network. Use dedicated credentials and review the [trust boundaries](docs/runtime.md#trust-boundaries) before connecting personal data.

## Explore the code

Start with [deploy.py](deploy.py) to see how the Modal Functions fit together. Follow a turn from the [gateway](cloudfolk/gateway.py) through the [Pi harness](cloudfolk/harness.py) to the [shell executor](cloudfolk/computer.py).

| Directory | Contents |
| --- | --- |
| [cloudfolk/](cloudfolk) | Python runtime, Pi tools, file access, watches and integrations |
| [sandbox/](sandbox) | Shell runner and utilities that execute inside the Sandbox |
| [web/](web) | React app, workspace editor and UI tests |
| [tests/](tests) | Offline Python tests |
| [smoke/](smoke) | Opt-in Modal integration checks |
| [experiments/](experiments) | Sandbox timing probe and sample results |

With the virtual environment active, run `python -m unittest`, `pnpm check`, `pnpm test` and `pnpm build`.

[User guide](docs/guide.md) · [Runtime and recovery](docs/runtime.md) · [Integration tests](docs/runtime.md#verification) · [MIT license](LICENSE)
