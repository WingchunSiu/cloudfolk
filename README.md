# Cloudfolk

Run a persistent personal agent in your own [Modal](https://modal.com) workspace. Close the browser and the agent can still check for replies, run scheduled tasks and pick up a conversation days later.

Cloudfolk runs the default agent, Pi, in a Modal Function. A shell command wakes a Linux Sandbox. Chat, file edits and background checks can all run while that machine sleeps. You can also [bring your own agent](docs/deployment.md#bring-your-own-agent).

[Quick start](#quick-start) · [Deploy on Modal](docs/deployment.md) · [User guide](docs/guide.md) · [How it works](docs/runtime.md)

![Cloudfolk local preview with a draft chat message and a Kyoto itinerary open in Agent Computer](docs/preview.png)

## Quick start

Try the local preview with Node.js 24+, pnpm 11, Python 3.11 and [uv](https://docs.astral.sh/uv/). No account or API key is required.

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

Open [localhost:8186](http://127.0.0.1:8186). The preview uses scripted replies and a sample data source. It saves real files locally and has no shell or cloud access.

- Open **Computer → Files → New file**, save a note as `trips/plan.md` and reopen it in a new chat.
- In **Updates**, create a watch on the sample source and choose **Simulate change**. Look for the notification in **Main chat**.
- Schedule a message a minute ahead. Leave the demo server running, close the tab and come back to the same thread.

The demo stores state under `.local/`. Set `CLOUDFOLK_DEMO_DIR` to a fresh directory for a clean run. Keep any deployment tokens in `.local/` safe.

## Run a live agent

Follow the [deployment guide](docs/deployment.md) to configure a model endpoint and run `python setup_cloud.py`. The helper builds the UI, creates missing Modal Secrets and deploys the app. Model calls, scheduled Functions, storage and Sandbox time can incur charges.

Try these tasks with the bundled agent. Open **Agent Computer** to inspect tool calls, files and shell output.

| Task | What runs |
| --- | --- |
| Watch an email thread for replies | After [Google authorization](docs/deployment.md#google-setup-for-deployment-owners), a scheduled Function checks Gmail every 15 minutes. |
| Summarize a saved itinerary | The agent reads the workspace from a Function and calls the model. |
| Plot a CSV with Python | The agent runs Python in the Sandbox and saves the chart in the shared workspace. |

## What persists?

Each chat has a separate session. All chats share the same files and computer. The default worker restores the session for each turn and saves it when the turn succeeds.

- **Between commands** the Sandbox pauses after two idle minutes. Installed packages survive a resume. Running processes and open connections end.
- **Across a rebuild** conversations, memory, schedules and synced files under `/home/agent` survive on two independent Volumes. Changes elsewhere on the old machine are lost.
- **With a custom agent** your CLI runs inside the Sandbox on every turn. Store its session under `$HOME` and use `CLOUDFOLK_THREAD` to identify the conversation.

Cloudfolk is experimental and designed for one owner. Anyone with the app token can use your workspace. The agent can execute commands and reach the network. Use dedicated credentials and trusted images. Review the [runtime and recovery notes](docs/runtime.md) before connecting personal data.

## Development

Run these checks with the virtual environment active.

```sh
python -m unittest
pnpm check
pnpm test
pnpm build
```

See the [source map](docs/runtime.md#source-map), [Modal integration tests](docs/runtime.md#verification) and [design notes in Chinese](docs/context-and-events.md).

## License

[MIT](LICENSE) © Michael Siu
