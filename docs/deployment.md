# Deploy Cloudfolk on Modal

[Quick start](../README.md) · [User guide](guide.md) · [Runtime](runtime.md)

## First deployment

Start from the [local setup](../README.md#quick-start) in the repository root with the virtual environment active. Choose an unused app name in your own Modal environment. Deployment updates an existing app of the same name. The web URL is public, with token protection on the APIs. The scheduler runs every minute. Compute, storage and model calls can incur charges. Set a workspace spending limit before experimenting.

1. Run `modal setup` if needed. Check the selected profile with `modal profile current`.
2. For a [Modal Model API](https://modal.com/docs/guide/model-apis), create a model endpoint and a dedicated proxy token. Set the API base including `/v1` and the model ID from its dashboard example. When prompted for a key, enter the token in `ID.SECRET` format. Only use an endpoint and account you trust.
3. Run the setup helper. It builds the UI, creates missing named Secrets and invokes `modal deploy deploy.py`.

```sh
export CLOUDFOLK_APP=cloudfolk
export CLOUDFOLK_BASE_URL=https://YOUR-ENDPOINT.modal.direct/v1
export CLOUDFOLK_MODEL=YOUR_MODEL_ID
python setup_cloud.py
```

For OpenAI, omit `CLOUDFOLK_BASE_URL` and set `CLOUDFOLK_MODEL=openai/gpt-4.1-mini`. The helper prompts for an OpenAI key. For other Pi catalog models, check the environment allowlist in [harness.py](../cloudfolk/harness.py), pre-create a dedicated Modal Secret with the provider's key and set `CLOUDFOLK_MODEL_SECRET` to its name. See [.env.example](../.env.example) for non-sensitive settings. Export them in your shell. The helper leaves existing secrets untouched.

Sign in at the printed URL with the token from `.local/<app>-access.txt` (mode 0600). Store a private backup. The browser keeps it in session storage. To rotate, change `CLOUDFOLK_TOKEN` in the named access Secret, update your local copy, redeploy, then sign in again. Keep the same environment variables on redeploy. Never commit or put credentials in a URL.

## Updating an existing deployment

Keep your app name, environment and Secrets. Rebuild the UI and run `python setup_cloud.py` while the agent is idle. The bundled Pi worker imports the previous session from the home Volume on first use and saves future checkpoints on the control Volume. Back up both Volumes before upgrading. Custom CLIs continue to use their own session storage.

## Check the deployment

Try “Save Friday in itinerary.md” and check **Computer → Files**. Then ask “Use bash to uppercase that file into upper.txt”. The Activity header distinguishes **Function only** from **Function + Sandbox** for each new turn. Open **Computer → Computer settings**, read the warning and rebuild while idle. Return to the original chat and ask for the note and previous conversation. Use **Schedules** for one-time prompts or a 24-hour interval (fixed elapsed time across DST). Replies appear in the original chat. Each chat has a separate Pi session and shares the same home. The first turn can take longer while the image builds.

## Bring your own agent

Set `CLOUDFOLK_IMAGE` to a trusted public Linux image with `sh`, coreutils and an executable named `cloudfolk-agent` on `PATH`. Create a dedicated Modal Secret for the CLI and export its name before running the setup helper.

```sh
export CLOUDFOLK_IMAGE=registry.example.org/my-agent:1
export CLOUDFOLK_MODEL_SECRET=my-agent-model
python setup_cloud.py
```

The [custom runner](../cloudfolk/computer.py) invokes your CLI once per turn inside the Sandbox. This includes text-only replies. Your image has access to its model credentials.

| Interface | Contract |
| --- | --- |
| Working directory | `/home/agent/workspace` with `HOME=/home/agent` |
| Input | UTF-8 prompt on stdin through EOF, prefixed with any selected memory |
| Conversation | `CLOUDFOLK_THREAD` is the thread ID. Save your session under `$HOME` to resume it. |
| Output | Write the final answer to stdout and exit zero. Chat truncates answers beyond 24,000 characters. |

Changing the image requires a rebuild. Custom agents own their tool integrations. The bundled Pi extension, MCP search and live tool events are specific to the default worker.

## Google setup for deployment owners

Configure a [Google Web application OAuth client](https://developers.google.com/identity/protocols/oauth2/web-server) once for the deployment. People connecting their personal account only see the Google consent flow. Without a configured OAuth client, Gmail and Calendar are unavailable. Public web monitoring and local memory still work.

1. Deploy once to get the Modal Web Function URL. Use its exact HTTPS origin followed by `/google/callback` as the authorized redirect URI. For a custom domain set `CLOUDFOLK_PUBLIC_URL` to that origin. Loopback HTTP is for local testing only.
2. Enable the Gmail and Calendar APIs, configure consent and create a [Web application client](https://console.cloud.google.com/auth/clients). Add test users if required by your Google project.
3. In the Modal dashboard create a dedicated Secret with two entries named `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`. Set `CLOUDFOLK_GOOGLE_OAUTH_SECRET` to the **name** of this Modal Secret in the deployment environment. Keep the same app and model settings. Run `python setup_cloud.py` and keep the variable set on redeploys. Only the control and Google reader Functions receive the credential.

**Upgrading an existing workspace.** Browser submission of OAuth client credentials has been removed. Provision the same client ID and secret in Modal to keep an existing grant usable. A different client ID requires new consent. Disconnect the original account before switching accounts. The setup helper creates a separate `<app>-google-key` Secret.

### Access and limits

- The OAuth client secret lives in Modal Secrets. The refresh token is encrypted in `google.enc` on the control Volume using the dedicated key. Keep that key across redeploys. No Google credentials go to Pi. Disconnecting removes the local grant and stops Google watches. Cloudfolk attempts revocation at Google. If it fails, remove access in your Google account. The configured web client, earlier alerts, Pi sessions and chats remain.
- The granted Gmail read scope permits reading bodies. The implementation requests account identity and message metadata only. [Gmail search](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.messages/list) returns up to ten subjects, senders and dates. Search watches retain up to 200 recently observed IDs. Tracking a reply resolves a unique [Gmail thread](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.threads/get), takes a baseline, then checks that thread for newly seen inbound messages. Drafts, sent, spam and trash are excluded. Multiple matches require clarification. This follows the conversation, not the precise parent of a reply.
- [Calendar](https://developers.google.com/workspace/calendar/api/v3/reference/events/list) covers the next seven days on the primary calendar, up to 20 events. Changes to titles, times, locations and upcoming items leaving the results can generate alerts. Normal expiry is ignored.
- After linking, Pi can request metadata with no additional per-call consent. Requested data can reach the model and persist in Pi history. The agent has shell and network access. Use trusted agents and treat returned text as untrusted. Manual previews and scheduled change checks stay outside the model until you choose to share them. There are no Gmail or Calendar write tools.
- The existing 15-minute poll can miss short-lived changes and bursts. Notifications are delivered inside Cloudfolk. There is no background mail sync, email delivery or operating-system push.

## Upgrade an existing workspace

On the first turn in an older chat, the worker imports its native JSONL from `/home/agent/sessions/` (up to 64 MiB) if the control Volume has no checkpoint. The old file stays in place. New checkpoints live only on the control Volume. Back up both Volumes before switching versions. Returning to an older worker would resume the older checkpoint.

The two-minute idle timeout applies when creating a Sandbox. Redeploying the app does not change an existing Sandbox’s settings. If you rebuild, save anything you need from outside the home Volume first.

## Stop or retire a deployment

Stop the deployed app in Modal to disable the gateway and scheduler. Check the Sandboxes tab and terminate the app's personal sandbox separately when retiring it. Keep the home and control Volumes for recovery. Use a fresh app name for a clean test. Remove only the named resources of a disposable deployment after exporting anything needed.
