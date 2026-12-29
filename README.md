# Cloudfolk

A personal agent in your own Modal workspace. Start a chat, schedule a question for later, or replace the computer while keeping your conversations and files. This is an experimental single-owner app.

The web app and scheduler run as Modal Functions. The agent CLI runs in a Persistent Sandbox. Its working directory and session files live on a separate Volume so a rebuild can replace the Sandbox without replacing the workspace.

| Component | Code | What survives a rebuild |
| --- | --- | --- |
| Journal | [ledger.py](ledger.py), [notes.py](notes.py) | Messages, scheduled work, watches and Markdown notes on the control Volume |
| Execution | [deploy.py](deploy.py), [computer.py](computer.py) | Synced files under `/home/agent` on the home Volume |
| Background checks | [watches.py](watches.py), [sources.py](sources.py) | Baseline and pending alerts in the journal |

A pause saves the root filesystem and stops processes. A rebuild discards the old root. Both preserve the two Volumes. Use [the state test](smoke_state.py) to verify this with disposable resources.

## Try it locally

Use Node 24+, pnpm 11, Python 3.11 and uv. Clone the repository and start a local demo with these commands.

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

Open [localhost:8186](http://127.0.0.1:8186). This loopback-only demo has simulated replies, local state under `.local/state.json` and no shell or cloud access. No seed data is required. Send a message, refresh, and use Schedule to send another message a minute later. The local server must stay running for the scheduler. To try a fresh demo set `CLOUDFOLK_DEMO_DIR` to a new directory. Keep your access token file separate from any resets.

## Chat and context

Opening the app without a thread link takes you to **Main chat**, a stable thread in your personal workspace. Pi resumes that session on each turn. **New chat** starts its own session. Existing thread links and scheduled messages keep their original thread IDs. Sessions share files and a computer, so separate chats provide context separation, not access control. Cloudfolk does not automatically add previous chats to a new prompt.

- Select text in a reply and click **Bring to main** to append it to your Main chat draft. Without a selection this copies the entire reply. Review and send when ready. **Quote** does the same in the current chat.
- Enter sends and Shift+Enter adds a line. Drafts stay in memory while you switch chats in this tab. Reloading the page discards unsent drafts.
- Use ⌘K (Ctrl+K) to search saved prompts and replies. ⌘⇧O (Ctrl+Shift+O) opens a new chat. The timeline opens with the latest 40 turns. Search also covers older messages.
- The app shows queued and running status while waiting for the complete reply. The gateway does not stream tokens. Retry uses the same message ID if delivery was uncertain. A task flagged for review still requires manual acknowledgement.

## Memory and updates

Open **Memory** or enter `/remember I follow the MATS summer program` in chat. The editor also opens for `记住：我在关注 MATS 暑期项目` or the notebook button on a reply. Check the text before saving. Each note is a Markdown file under `memory/<uuid>.md` on the private control Volume, with a metadata comment for revision checks. This keeps notes independent of the guest image and writable workspace.

Pin up to three preferences for every turn. When a worker claims a question or scheduled prompt it reads the current files, then chooses up to five notes including pins by matching English terms and adjacent Chinese characters. Try asking about MATS in a new chat. Pi receives these notes in the appended system prompt. Custom agents get them as a prefix on stdin. Notes are visible to the selected agent and model. Keep secrets out of them. Removing a note stops future retrieval. It cannot redact earlier chats, model requests, active turns or saved files. Up to 100 notes of 600 characters each are supported. The owner can save directly or ask Pi to save a note. There is no automatic extraction.

Open **Updates → Sources** or type `/watch https://www.matsprogram.org/faq AoE`. Preview the matching text, then click **Watch changes**. The command opens an editable form and sends nothing to Pi. Use a direct public HTTPS URL without query parameters, redirects or login. Monitoring reads static HTML or text up to 2 MB and compares normalized matching text fragments. It does not run JavaScript or judge semantic changes. Choose a distinctive keyword to reduce noise.

- The first successful check establishes a baseline. The minute sweep dispatches checks every 15 minutes. Use **Watches → Check now** to check sooner. A failed check leaves the last successful baseline intact. Stop watching to drop the watch and ignore outstanding checks.
- There are at most 12 watches. The serialized control writer saves the observed version and notification together. Alerts appear as plain text in **Inbox** and **Main chat**, consume journal space and stay after stopping a watch. Check errors appear under Watches. There are no push notifications outside the app.
- Checking sources runs in short Modal Functions without waking the personal sandbox or calling a model. A preview stays outside Pi unless you add it to a draft and send. Review excerpts carefully. Untrusted content in a prompt can influence shell and web tools.
- The offline preview only has a sample source. Create a watch, click **Simulate change** and open the unread update. Sample checks simulate a new version every time.

## Natural language and Google

In hosted Pi, try “Watch https://www.matsprogram.org/faq for changes to the text mentioning AoE”, “Keep an eye on the interview email I sent Alex. Tell me when they reply”, “Is anything on my calendar this week?”, “Remember I prefer concise answers” or “What are you watching? Stop watching that FAQ.”

The bundled Pi extension calls the worker over the turn's existing process streams. The worker validates the operation and arguments and limits each turn to 12 calls. It can save a note, search Gmail headers, read upcoming Calendar events, create watches for pages, email searches, particular email conversations or Calendar changes, list watches and stop them. Custom images do not load this extension. The chat is the primary way to delegate these requests. **Updates** still supports reviewing results, previewing filters and managing watches by hand.

### First connection

When a Google tool requires authorization, the conversation offers **Connect Google**. Use this card to resume the original request automatically after consent. The sidebar also offers an independent connection. Signing in redirects this tab to Google. Finish in the same tab within ten minutes. If you signed in separately, click the original card and choose **Continue request**.

### Google setup for deployment owners

Configure a [Google Web application OAuth client](https://developers.google.com/identity/protocols/oauth2/web-server) once for the deployment. People connecting their personal account only see the Google consent flow. Without a configured OAuth client, Gmail and Calendar are unavailable. Public web monitoring and local memory still work.

1. Deploy once to get the Modal Web Function URL. Use its exact HTTPS origin followed by `/google/callback` as the authorized redirect URI. For a custom domain set `CLOUDFOLK_PUBLIC_URL` to that origin. Loopback HTTP is for local testing only.
2. Enable the Gmail and Calendar APIs, configure consent and create a [Web application client](https://console.cloud.google.com/auth/clients). Add test users if required by your Google project.
3. In the Modal dashboard create a dedicated Secret with two entries named `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`. Set `CLOUDFOLK_GOOGLE_OAUTH_SECRET` to the **name** of this Modal Secret in the deployment environment. Keep the same app and model settings. Run `python setup_cloud.py` and keep the variable set on redeploys. Only the control and Google reader Functions receive the credential.

**Upgrading an existing workspace.** Browser submission of OAuth client credentials has been removed. Provision the same client ID and secret in Modal to keep an existing grant usable. A different client ID requires new consent. Disconnect the original account before switching accounts. The setup helper creates a separate `<app>-google-key` Secret. Computers that predate the Pi tools require one rebuild while idle. Back up files outside HOME before rebuilding.

### Access and limits

- The OAuth client secret lives in Modal Secrets. The refresh token is encrypted in `google.enc` on the control Volume using the dedicated key. Keep that key across redeploys. No Google credentials go to Pi. Disconnecting removes the local grant and stops Google watches. Cloudfolk attempts revocation at Google. If it fails, remove access in your Google account. The configured web client, earlier alerts, Pi sessions and chats remain.
- The granted Gmail read scope permits reading bodies. The implementation requests account identity and message metadata only. [Gmail search](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.messages/list) returns up to ten subjects, senders and dates. Search watches retain up to 200 recently observed IDs. Tracking a reply resolves a unique [Gmail thread](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.threads/get), takes a baseline, then checks that thread for newly seen inbound messages. Drafts, sent, spam and trash are excluded. Multiple matches require clarification. This follows the conversation, not the precise parent of a reply.
- [Calendar](https://developers.google.com/workspace/calendar/api/v3/reference/events/list) covers the next seven days on the primary calendar, up to 20 events. Changes to titles, times, locations and upcoming items leaving the results can generate alerts. Normal expiry is ignored.
- After linking, Pi can request metadata with no additional per-call consent. Requested data can reach the model and persist in Pi history. The agent has shell and network access. Use trusted agents and treat returned text as untrusted. Manual previews and scheduled change checks stay outside the model until you choose to share them. There are no Gmail or Calendar write tools.
- The existing 15-minute poll can miss short-lived changes and bursts. Notifications are delivered inside Cloudfolk. There is no background mail sync, email delivery or operating-system push.

## Deploy your own copy

Run the following commands in this directory with the same virtual environment active. Choose an unused app name in your own Modal environment. Deployment updates an existing app of the same name. The web URL is public, with token protection on the APIs. A minutely scheduler, storage, model calls and compute can incur charges. Set a workspace spending limit before experimenting.

1. Run `modal setup` if needed. Check the selected profile with `modal profile current`.
2. For a [Modal Model API](https://modal.com/docs/guide/model-apis), create a model endpoint and a dedicated proxy token. Set the API base including `/v1` and the model ID from its dashboard example. When prompted for a key, enter the token in `ID.SECRET` format. Only use an endpoint and account you trust.
3. Run the setup helper. It builds the UI, creates missing named Secrets and invokes `modal deploy deploy.py`.

```sh
export CLOUDFOLK_APP=cloudfolk
export CLOUDFOLK_BASE_URL=https://YOUR-ENDPOINT.modal.direct/v1
export CLOUDFOLK_MODEL=YOUR_MODEL_ID
python setup_cloud.py
```

For OpenAI, omit `CLOUDFOLK_BASE_URL` and set `CLOUDFOLK_MODEL=openai/gpt-4.1-mini`. The helper prompts for an OpenAI key. For other Pi catalog models, pre-create a dedicated Modal Secret with the provider's expected environment variables and set `CLOUDFOLK_MODEL_SECRET` to its name. See [.env.example](.env.example) for non-sensitive settings. Export them in your shell. The helper leaves existing secrets untouched.

Sign in at the printed URL with the token from `.local/<app>-access.txt` (mode 0600). Store a private backup. The browser keeps it in session storage. To rotate, change `CLOUDFOLK_TOKEN` in the named access Secret, update your local copy, redeploy, then sign in again. Keep the same environment variables on redeploy. Never commit or put credentials in a URL.

Try asking Pi to save a short note in `~/workspace`. Open **Computer → Computer settings**, read the warning and rebuild while idle. Return to the original chat and ask for the note and previous conversation. Use **Schedules** for one-time prompts or a 24-hour interval (fixed elapsed time across DST). Replies appear in the original chat. Each chat has a separate Pi session and shares the same home. The first turn can take longer while the image builds.

## Agent Computer

In the hosted Pi app, open **Computer** beside the chat or click the activity button above a reply. Add `?computer=1` before the thread hash to open it directly. On mobile it opens full screen. Choose a starter in a new chat, edit the prompt and send.

- **Research a topic** asks Pi to run `web-search --source hn 'SQLite'`, save a linked brief and open it with `show-file sqlite.md`. The built-in guest command also accepts `--source github` for repositories and `--source wiki` for Wikipedia. The shell command requires an explicit source. General search uses Pi's MCP integration below.
- **Plot a weather forecast** fetches public data from Open-Meteo and draws a PNG using Pillow. Try a second turn asking Pi to read the saved CSV and redraw it in Fahrenheit without another network call.
- **Build a reading list** searches public GitHub projects. Schedule a follow-up asking Pi to compare a new list against the previous file.

For a live web check, ask “When is the next MATS application deadline? Verify the date and time zone on the official website.” Look for **Web search** and **Read web page** in Activity, then follow the cited page. Pi chooses when to call each tool. A successful call alone does not establish that the answer is correct.

The bundled Pi CLI loads its [built-in MCP client](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/mcp.md) with a temporary configuration for [Parallel](https://parallel.ai/mcp). Only `web_search` and `web_fetch` are enabled from that server. The anonymous service needs no additional key and can rate-limit or fail. Search requests and page URLs go to Parallel. Use public information only. The system prompt guides the model, without enforcing a network boundary. Activity shows tool status and provider or domain names. The guest viewer shows returned source titles and links, not a browser rendering of the pages.

The built-in agent runs in Pi JSON mode. The worker reads tool events as they happen, coalesces pending updates and saves per-turn snapshots on the control Volume. The authenticated UI polls for revisions while a task runs. Expect a delay of a few seconds, especially on cold starts. Chat text arrives on completion. A completed turn retains up to 32 recent actions, limited shell excerpts, 3 display captures and 8 file previews. The activity panel follows the current chat. Custom agents keep the stdout contract and the offline demo has no live tools.

Each Pi invocation with tools gets a private Xvfb display with Openbox. Search and `show-file` open a graphical viewer. After the viewer opens the guest samples the actual display about once per second and sends changed JPEG frames. This is read-only, with no VNC port, mouse control or shared desktop session. Files persist in the home Volume. The Files tab snapshots changed regular files at the workspace root after tool calls. Text previews (.md, .txt, .csv) are capped at 12,000 characters each. PNG previews share a 400,000 byte limit. Larger files and subdirectories remain in the workspace.

**Privacy**. Activity and file previews are stored separately from chat on the same private control Volume and available to the signed-in owner. Pattern filtering for common secrets is best effort. Screenshots and PNGs are not redacted. Use a dedicated sandbox for demos and avoid sensitive material. Gmail and Calendar require separate authorization and are off by default.

**Upgrading**. Existing Pi computers created before this image need a one-time rebuild via Computer settings. Back up changes outside `/home/agent` first. Existing messages show no historical activity until a new turn runs.

## What runs where

See the [design notes on context, connectors and background work](docs/context-and-events.md) (Chinese) for proposed additions.

- A Modal Web Function serves React and a FastAPI gateway. The gateway persists a request ID and prompt before dispatch. The browser can close once the request has been accepted.
- One serialized control Function owns a separate v2 Volume, `<app>-control`. It reloads the journal, applies one change and commits it before returning. The JSON journal is designed for light use by one owner, with a limit of 1,000 messages and 100 schedules. It is read in full. Archive before hitting the limit. Avoid overlapping deploys and additional writers. This design has no distributed lock or transactional failover.
- A Modal Cron sweep checks due schedules and queued work every minute. Missed daily runs coalesce into one. A missed dispatch can be picked up on the next sweep. Duplicate message IDs return the existing record. A single worker claims one turn and runs Pi inside the user's computer. A failed or uncertain turn pauses the queue. Check for ongoing processes and side effects before acknowledging it. Acknowledgement skips that turn. No external action is automatically replayed.
- The [Persistent Sandbox](https://modal.com/docs/guide/sandbox-persistence) pauses after 10 idle minutes and resumes on use. The session ceiling is 24 hours. Cloudfolk bounds an individual command to six hours. The remaining session lifetime may be shorter. Pausing loses processes, RAM and connections. Automatic rotation is deferred. The experimental SDK is pinned because the stable version tested had different pause semantics.
- The [v2 Volume](https://modal.com/docs/guide/volumes) named `<app>-home` holds `/home/agent`. The worker sets HOME, uses `workspace/`, stores native Pi JSONL under `sessions/`, and syncs before confirming success. A rebuild waits for termination before attaching the home to a fresh sandbox. Only synced files in the home survive replacement. System packages outside the mount survive normal pause/resume. A Volume provides no undo for file deletion. Back up important files independently.
- The browser token and journal stay outside the guest. The model Secret is available to agent commands. Use minimal credentials and a dedicated environment. The agent can make network requests and modify files. The prompt asks before sensitive operations, but no enforcement or approval system exists. Use only trusted agents and inputs. No Telegram, token-spend enforcement or multi-user isolation in this preview.

To bring your own agent, set `CLOUDFOLK_IMAGE` to a trusted public Linux image with a shell, coreutils and an executable `cloudfolk-agent` on PATH. Provide a dedicated `CLOUDFOLK_MODEL_SECRET`. The command receives UTF-8 prompt text including any selected memory on stdin through EOF and `CLOUDFOLK_THREAD` in the environment. Persist your own state under HOME and write the final answer to stdout, exiting zero. Output is limited to 24,000 characters in chat. Changing images requires a rebuild. Project trust and extension discovery stay disabled for Pi. The managed web tools only apply to bundled Pi invocations with tools enabled.

Stop the deployed app in Modal to disable the gateway and scheduler. Check the Sandboxes tab and terminate the app's personal sandbox separately when retiring it. Keep the home and control Volumes for recovery. Use a fresh app name for a clean test. Remove only the named resources of a disposable deployment after exporting anything needed.

## Verification

```sh
python -m unittest -v
uvx ruff@0.15.5 check *.py guest/*.py
pnpm check
pnpm test
pnpm build
```

The following opt-in checks create temporary, billable resources in your selected Modal workspace and clean up on normal exit. The cloud test briefly exposes an authenticated web app. Check the workspace after a forced interruption.

```sh
python smoke.py                  # persistent root and separate home across pause and replacement
python smoke.py --ephemeral      # replacement baseline
python smoke_state.py            # edit state while the machine stays paused
python experiments/probe.py      # five timing trials on disposable Sandboxes
python smoke_pi.py --fixture     # real Pi, local scripted model, cold session recovery
python smoke_cloud.py            # hosted UI/API, worker, rebuild, scheduled follow-up, scripted model
python smoke_pi.py               # two live prompts using your configured model secret
```

The protocol fixture only echoes a marker if Pi includes it in prior user messages. It cannot establish model quality or real-provider availability.


The [timing sample](experiments/observations.json) records local wall-clock milliseconds from five runs with a minimal image. In the separate state test, the control Function uses the app’s journal code. Updating a workspace file via the Volume SDK is an experiment with the Sandbox paused and no concurrent writer. The web UI supports note editing and saved file previews. It does not expose arbitrary home directory writes.

## License

[MIT](LICENSE)
