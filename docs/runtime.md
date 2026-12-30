# Cloudfolk runtime

[Quick start](../README.md) · [User guide](guide.md) · [Deployment](deployment.md)

## From a message to a reply

1. A Modal Web Function serves React and the FastAPI gateway. The gateway saves the request ID and prompt before dispatch. Once it accepts the request, you can close the browser. Sending the same ID again returns the existing record.
2. A single worker claims a turn. It restores the thread’s native Pi session, updates the working directory in its JSONL header and starts Pi in a temporary directory. Agent discovery and Pi’s built-in machine tools are disabled.
3. File tools call the control Function directly. Shell commands run in the [Persistent Sandbox](https://modal.com/docs/guide/sandbox-persistence). A custom CLI runs there for the whole turn.
4. On success, the worker checkpoints the session and records the reply. The gateway reads the saved result when the browser reconnects.

A scheduled Function checks for due tasks and queued work every minute. It can pick up a missed dispatch on the next sweep. Missed daily runs coalesce into one. Routine watches run in separate Functions and can record alerts without calling the model.

## When does the Sandbox wake up?

A conversation can span months. The bundled Pi process runs for one turn. The Sandbox can stay warm across several turns and pause while the conversation continues.

The model chooses a tool. The [harness](../cloudfolk/harness.py) decides where it runs. For example, `workspace_read("report.md")` reads the home Volume through a Function. Running `cat report.md` through `sandbox_bash` needs the Sandbox even though the user asked to read a file in both cases.

| Operation | Execution |
| --- | --- |
| Chat or a scheduled prompt | A Function starts Pi. The tools it calls determine whether it needs a Sandbox. |
| Workspace tools and the Files panel | A control Function accesses the home Volume. A save can pause an existing Sandbox to prevent conflicting writes. |
| An existing email, calendar or web watch | A scheduled Function checks the source without starting Pi or the Sandbox. |
| `sandbox_bash` | The worker reuses the current Sandbox, resumes a paused one on execution, or creates one on first use. |
| Manual create or rebuild | The worker provisions a computer and verifies the home mount directly. |
| A custom CLI | The whole turn runs in the Sandbox, including text replies. |

## Storage and writes

| [Modal Volume](https://modal.com/docs/guide/volumes) | Contents | Mounted by |
| --- | --- | --- |
| `<app>-control` | Journal, Pi sessions, notes, schedules and watches | Control Function |
| `<app>-home` | Files under `/home/agent`, including `~/workspace` | Control Function and Sandbox |

The control Function serializes writes. It reloads the journal, applies one change and commits before returning. The entire JSON journal is read on each request. It supports 1,000 messages and 100 schedules. Archive important data before reaching those limits. Overlapping deployments or external writers bypass this coordination. There is no distributed lock or transactional failover.

Only the active job can save on behalf of the agent. Replacing a file requires the last observed revision. A shell command starts in `~/workspace` and syncs the home directory before returning, so a shell write can invalidate an editor’s revision. See [workspace files](guide.md#workspace-files) for conflict handling.

## Pauses, rebuilds and recovery

- **Pause.** After two idle minutes, the Sandbox pauses. Its root filesystem survives, including system packages. RAM, processes and connections are lost. The next command resumes the machine.
- **Rebuild.** The worker waits for the old Sandbox to terminate before attaching the home Volume to its replacement. Only synced files on the Volumes survive. Back up both Volumes independently. A rebuild cannot undo a file deletion.
- **Interrupted turn.** Files or external systems may have changed before the checkpoint was saved. An uncertain turn pauses the queue. Check for running processes and side effects before acknowledging it. Acknowledgement skips the turn. Cloudfolk does not automatically repeat the command.

The session ceiling is 24 hours. Cloudfolk limits an individual command to six hours, subject to the remaining session lifetime. There is no proactive session rotation. The experimental Modal SDK is pinned because the stable version tested had different pause semantics.

## Trust boundaries

The browser token and journal stay outside the Sandbox. With Pi, the worker Function receives the model credentials. Shell commands do not receive the model Secret. Custom images receive their own model Secret directly. Use dedicated credentials.

The agent can make network requests and modify files. Instructions to ask before sensitive actions are prompts. Cloudfolk has no enforced approval step, token budget or multi-user isolation. Review the [Google access limits](deployment.md#access-and-limits) before connecting an account.

See the [design notes in Chinese](context-and-events.md) for ideas on future background tasks and memory.

## Source map

| Component | Code | Responsibility |
| --- | --- | --- |
| Journal | [ledger.py](../cloudfolk/ledger.py), [notes.py](../cloudfolk/notes.py) | Messages, scheduled work, watches and Markdown notes on the control Volume |
| Agent loop | [harness.py](../cloudfolk/harness.py), [cloudfolk/pi_tools.ts](../cloudfolk/pi_tools.ts) | Native Pi sessions on the control Volume |
| Shell and custom agents | [deploy.py](../deploy.py), [computer.py](../cloudfolk/computer.py) | Synced files under `/home/agent` on the home Volume |
| Workspace editor | [workspace_files.py](../cloudfolk/workspace_files.py) | Direct access to the home Volume through the control Function |
| Background checks | [watches.py](../cloudfolk/watches.py), [sources.py](../cloudfolk/sources.py) | Baseline and pending alerts in the journal |

## Verification

```sh
python -m unittest -v
uvx ruff@0.15.5 check *.py cloudfolk sandbox smoke tests experiments
pnpm check
pnpm test
pnpm build
```

The following opt-in checks create temporary, billable resources in your selected Modal workspace and clean up on normal exit. The cloud test briefly exposes an authenticated web app. Check the workspace after a forced interruption.

```sh
python -m smoke.sandbox             # persistent root and separate home across pause and replacement
python -m smoke.sandbox --ephemeral # replacement baseline
python -m smoke.state               # edit state while the machine stays paused
python experiments/probe.py         # five timing trials on disposable Sandboxes
python -m smoke.pi --fixture        # two Function invocations, real Pi and a scripted model
python -m smoke.pi --custom         # custom CLI contract in a disposable Sandbox
python -m smoke.cloud               # hosted API, paused Files, edit conflicts, rebuild and scheduled turn with scripted model
python -m smoke.pi                  # two live prompts using your configured model secret
```

The protocol fixture checks prior user messages for a marker and scripts file, watch and shell tool calls. The hosted test verifies no Sandbox exists before the first shell command and no wake occurs during a paused edit or recall. It cannot establish model quality or real-provider availability.

The [timing sample](../experiments/observations.json) records local wall-clock milliseconds from five runs with a minimal image. In the separate state test, the control Function uses the app’s journal code. Updating a workspace file via the Volume SDK is an experiment with the Sandbox paused and no concurrent writer. The cloud test separately exercises the Files API with implicit resume disabled on the probe client. It verifies that the Sandbox stays paused and that a subsequent guest edit defeats a stale save.
