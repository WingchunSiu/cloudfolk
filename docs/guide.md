# Using Cloudfolk

[Quick start](../README.md) · [Deployment](deployment.md) · [Runtime](runtime.md)

## Chat and context

Opening the app without a thread link takes you to **Main chat**, a stable thread in your personal workspace. Pi resumes that session on each turn. **New chat** starts its own session. Existing thread links and scheduled messages keep their original thread IDs. Sessions share files and a computer, so separate chats provide context separation, not access control. Cloudfolk does not automatically add previous chats to a new prompt.

- Select text in a reply and click **Bring to main** to append it to your Main chat draft. Without a selection this copies the entire reply. Review and send when ready. **Quote** does the same in the current chat.
- Enter sends and Shift+Enter adds a line. Drafts stay in memory while you switch chats in this tab. Reloading the page discards unsent drafts.
- Use ⌘K (Ctrl+K) to search saved prompts and replies. ⌘⇧O (Ctrl+Shift+O) opens a new chat. The timeline opens with the latest 40 turns. Search also covers older messages.
- The app shows queued and running status while waiting for the complete reply. The gateway does not stream tokens. Retry uses the same message ID if delivery was uncertain. A task flagged for review still requires manual acknowledgement.

## Memory and updates

Open **Memory** or enter `/remember I prefer trains for trips under four hours` in chat. The editor also opens for `记住：四小时以内的行程我更喜欢坐火车` or the notebook button on a reply. Check the text before saving. Each note is a Markdown file under `memory/<uuid>.md` on the private control Volume, with a metadata comment for revision checks. This keeps notes independent of the guest image and writable workspace.

Pin up to three preferences for every turn. When a worker claims a question or scheduled prompt it reads the current files, then chooses up to five notes including pins by matching English terms and adjacent Chinese characters. Try asking about trains in a new chat. Pi receives these notes in the appended system prompt. Custom agents get them as a prefix on stdin. Notes are visible to the selected agent and model. Keep secrets out of them. Removing a note stops future retrieval. It cannot redact earlier chats, model requests, active turns or saved files. Up to 100 notes of 600 characters each are supported. The owner can save directly or ask Pi to save a note. There is no automatic extraction.

Open **Updates → Sources** or type `/watch https://www.python.org/downloads/ Python`. Preview the matching text, then click **Watch changes**. The command opens an editable form and sends nothing to Pi. Use a direct public HTTPS URL without query parameters, redirects or login. Monitoring reads static HTML or text up to 2 MB and compares normalized matching text fragments. It does not run JavaScript or judge semantic changes. Choose a distinctive keyword to reduce noise.

- The first successful check establishes a baseline. The minute sweep dispatches checks every 15 minutes. Use **Watches → Check now** to check sooner. A failed check leaves the last successful baseline intact. Stop watching to drop the watch and ignore outstanding checks.
- There are at most 12 watches. The serialized control writer saves the observed version and notification together. Alerts appear as plain text in **Inbox** and **Main chat**, consume journal space and stay after stopping a watch. Check errors appear under Watches. There are no push notifications outside the app.
- Checking sources runs in short Modal Functions without waking the personal sandbox or calling a model. A preview stays outside Pi unless you add it to a draft and send. Review excerpts carefully. Untrusted content in a prompt can influence shell and web tools.
- The offline preview only has a sample source. Create a watch, click **Simulate change** and open the unread update. Sample checks simulate a new version every time.

## Natural language and Google

In hosted Pi, try “Watch https://www.python.org/downloads/ for changes to the Python releases”, “Keep an eye on the interview email I sent Alex. Tell me when they reply”, “Is anything on my calendar this week?”, “Remember I prefer concise answers” or “What are you watching? Stop watching the Python downloads page.”

The bundled Pi extension calls the worker over the turn's existing process streams. The worker validates the operation and arguments and limits each turn to 12 personal tool calls. It can save a note, search Gmail headers, read upcoming Calendar events, create watches for pages, email searches, particular email conversations or Calendar changes, list watches and stop them. Custom images do not load this extension. The chat is the primary way to delegate these requests. **Updates** still supports reviewing results, previewing filters and managing watches by hand.

### First connection

When a Google tool requires authorization, the conversation offers **Connect Google**. Use this card to resume the original request automatically after consent. The sidebar also offers an independent connection. Signing in redirects this tab to Google. Finish in the same tab within ten minutes. If you signed in separately, click the original card and choose **Continue request**.

See [Google setup and access limits](deployment.md#google-setup-for-deployment-owners) for the OAuth configuration and the data Cloudfolk reads.

## Agent Computer

In the hosted Pi app, open **Computer** beside the chat or click the activity button above a reply. Add `?computer=1` before the thread hash to open it directly. On mobile it opens full screen. Choose a starter in a new chat, edit the prompt and send.

- **Research a topic** asks Pi to run `web-search --source hn 'SQLite'`, save a linked brief and open it with `show-file sqlite.md`. The built-in guest command also accepts `--source github` for repositories and `--source wiki` for Wikipedia. The shell command requires an explicit source. General search uses Pi's MCP integration below.
- **Plot a weather forecast** fetches public data from Open-Meteo and draws a PNG using Pillow. Try a second turn asking Pi to read the saved CSV and redraw it in Fahrenheit without another network call.
- **Build a reading list** searches public GitHub projects. Schedule a follow-up asking Pi to compare a new list against the previous file.

For a live web check, ask “What is the latest stable version of Python? Check the official release page and include a link.” Look for **Web search** and **Read web page** in Activity, then follow the cited page. Pi chooses when to call each tool. A successful call alone does not establish that the answer is correct.

The bundled Pi CLI loads its [built-in MCP client](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/mcp.md) with a temporary configuration for [Parallel](https://parallel.ai/mcp). Only `web_search` and `web_fetch` are enabled from that server. The anonymous service needs no additional key and can rate-limit or fail. Search requests and page URLs go to Parallel. Use public information only. The system prompt guides the model, without enforcing a network boundary. Activity shows tool status and provider or domain names. MCP searches do not open a desktop. The separate shell command `web-search` opens its results in the Sandbox viewer.

The built-in agent runs in Pi JSON mode. The worker reads tool events as they happen, coalesces pending updates and saves per-turn snapshots on the control Volume. The authenticated UI polls for revisions while a task runs. Expect a delay of a few seconds, especially on cold starts. Chat text arrives on completion. A completed turn retains up to 32 recent actions, limited shell excerpts, 3 display captures and 8 file previews. The activity panel follows the current chat. Custom agents keep the stdout contract and the offline demo has no live tools.

Each shell invocation gets a private Xvfb display with Openbox. The `web-search` and `show-file` commands open a graphical viewer. After the viewer opens the guest samples the actual display about once per second and sends changed JPEG frames. This is read-only, with no VNC port, mouse control or shared desktop session. Files persist in the home Volume. The Activity tab retains snapshots of changed regular files at the workspace root after tool calls. Text previews (.md, .txt, .csv) are capped at 12,000 characters each. PNG previews share a 400,000 byte limit. Larger files and subdirectories remain in the workspace.

### Workspace files

**Computer → Files** reads the last synced contents of `~/workspace` directly from the home Volume through the control Function, even before the first turn. You can browse folders, edit UTF-8 files, preview Markdown and common images, upload and download. Creating a file with a nested path creates missing folders. The editor handles files up to 1 MiB and lists up to 500 entries per folder. It excludes hidden paths, symlinks, hard links and special files. All chats share this directory. The Files tab shows raw contents without the filtering used for Activity.

You can type during an agent turn. Drafts stay in browser memory when you switch panels and are lost on reload. Saving is disabled while a turn runs or awaits review. The same serialized Function handles job claims and saves. Before a save by the editor or the active agent it pauses a warm Sandbox and waits for it to stop, which ends background processes and adds resume latency to the next shell command. A paused Sandbox stays paused. The Function reloads home, compares the current content hash with the revision you opened, replaces the file and commits the Volume. Creating a file requires that path to be absent. A conflict returns HTTP 409 and keeps your draft. Avoid external writers and overlapping deployments as they bypass this coordination.

**Privacy.** Activity and file previews are stored separately from chat on the same private control Volume and available to the signed-in owner. Pattern filtering for common secrets is best effort. Screenshots and PNGs are not redacted. Use a dedicated sandbox for demos and avoid sensitive material. Gmail and Calendar require separate authorization and are off by default.
