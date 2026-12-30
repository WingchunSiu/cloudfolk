import {
  Bell,
  CalendarDays,
  Check,
  ChevronRight,
  Globe,
  Inbox,
  Mail,
  PenLine,
  Pin,
  Plus,
  RefreshCw,
  Trash2,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { type Job, type SourceDraft, type State, when } from "./chat";
import type { useWorkspace } from "./workspace";

type API = Pick<ReturnType<typeof useWorkspace>, "request" | "refresh">;
type Note = { id: string; text: string; pinned: boolean; revision: number; updated: number };
type Preview = { title: string; detail: string };
type Source = "gmail" | "calendar" | "web" | "sample";
export type Watch = {
  id: string;
  source: Source | "replies";
  label?: string;
  url: string;
  query: string;
  error?: string;
  checked?: number;
  count?: number;
  next: number;
};
const names = {
  replies: "Gmail replies",
  gmail: "Gmail",
  calendar: "Calendar",
  web: "Web page",
  sample: "Sample",
};
const icons = { replies: Mail, gmail: Mail, calendar: CalendarDays, web: Globe, sample: Bell };

function useAction() {
  const [busy, setBusy] = useState(false);
  const [error, fail] = useState("");
  async function run(fn: () => Promise<void>) {
    if (busy) return;
    setBusy(true);
    fail("");
    try {
      await fn();
    } catch (e) {
      fail((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return { busy, error, run };
}

export function Memory({ request, initial }: { request: API["request"]; initial: string }) {
  const [notes, set] = useState<Note[]>();
  const [edit, select] = useState<Note>();
  const [text, write] = useState(initial);
  const [pinned, pin] = useState(false);
  const [remove, confirm] = useState("");
  const field = useRef<HTMLTextAreaElement>(null);
  const { busy, error, run } = useAction();
  useEffect(() => {
    field.current?.focus();
    void run(async () => set(await request("memory")));
  }, []);
  function choose(note?: Note) {
    select(note);
    write(note?.text ?? "");
    pin(note?.pinned ?? false);
    confirm("");
    field.current?.focus();
  }
  return (
    <div className="personal">
      <p>
        Saved as Markdown across chats. Pin a note for every turn, or let Cloudfolk match it by
        keyword.
      </p>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void run(async () => {
            set(
              await request("memory", {
                id: edit?.id ?? crypto.randomUUID(),
                revision: edit?.revision ?? 0,
                text,
                pinned,
              }),
            );
            choose();
          });
        }}
      >
        <textarea
          ref={field}
          aria-label="Memory text"
          value={text}
          onChange={(e) => write(e.target.value)}
          placeholder="I prefer dates in Pacific time."
          maxLength={600}
        />
        <div className="pf-line">
          <label>
            <input type="checkbox" checked={pinned} onChange={(e) => pin(e.target.checked)} />
            Always include
          </label>
          <small>{text.length} / 600</small>
        </div>
        {text.length > 600 && (
          <small role="alert">Shorten this note to 600 characters before saving.</small>
        )}
        <div className="pf-line">
          {edit && (
            <button type="button" onClick={() => choose()}>
              Cancel
            </button>
          )}
          <button className="solid" disabled={busy || !notes || !text.trim() || text.length > 600}>
            {edit ? <Check /> : <Plus />}
            {edit ? "Save changes" : "Save memory"}
          </button>
        </div>
      </form>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <div className="pf-head">Saved notes {notes?.length}</div>
      {notes?.map((n) => (
        <div className="pf-item" key={n.id}>
          <div className="pf-grow">
            <div className="pf-text">{n.text}</div>
            <small>
              {n.pinned && (
                <>
                  <Pin /> Pinned ·{" "}
                </>
              )}
              {when(n.updated)}
            </small>
          </div>
          <button className="icon" title="Edit note" disabled={busy} onClick={() => choose(n)}>
            <PenLine />
          </button>
          {remove === n.id ? (
            <button
              className="pf-red"
              disabled={busy}
              onClick={() =>
                void run(async () => {
                  set(
                    await request(
                      "memory/" + n.id + "?revision=" + n.revision,
                      undefined,
                      "DELETE",
                    ),
                  );
                  if (edit?.id === n.id) choose();
                  confirm("");
                })
              }
            >
              Delete
            </button>
          ) : (
            <button
              title="Delete note"
              className="icon"
              disabled={busy}
              onClick={() => confirm(n.id)}
            >
              <Trash2 />
            </button>
          )}
        </div>
      ))}
      <small>
        {notes?.length === 0 ? "Your saved notes will appear here. " : ""}Deleting a note stops
        future recall. Existing chat history stays intact. Use /remember in chat to draft a note.
      </small>
    </div>
  );
}

export function Updates({
  initial,
  connect,
  request,
  refresh,
  state,
  open,
  quote,
}: {
  initial?: SourceDraft;
  connect: () => void;
  state: State;
  open: (id: string) => void;
  quote: (text: string) => void;
} & API) {
  const [tab, show] = useState<"Inbox" | "Watches" | "Sources">(initial ? "Sources" : "Inbox");
  const [source, select] = useState<Source>(state.demo ? "sample" : (initial?.source ?? "web"));
  const [url, address] = useState(initial?.url ?? "");
  const [query, filter] = useState(initial?.query ?? "");
  const [preview, results] = useState<Preview[]>();
  const { busy, error, run } = useAction();
  const events = state.jobs.filter((j) => j.notification).reverse();
  const unseen = events.filter((j) => !j.read);
  const watches = state.watches ?? [];
  const web = source === "web";
  const enabled = state.demo || web || state.google;
  const data = { source, query, url };
  const incomplete = busy || !enabled || (web && !url.trim());
  const id = useRef(crypto.randomUUID());
  function reset() {
    results(undefined);
    id.current = crypto.randomUUID();
  }
  async function read(items: Job[]) {
    await request(
      "inbox/read",
      items.map((j) => j.id),
    );
    await refresh();
  }
  return (
    <div className="personal">
      <div className="pf-tabs">
        {(["Inbox", "Watches", "Sources"] as const).map((t) => (
          <button key={t} disabled={busy} aria-pressed={t === tab} onClick={() => show(t)}>
            {t}{" "}
            {t === "Inbox" && unseen.length > 0
              ? unseen.length
              : t === "Watches" && watches.length > 0
                ? watches.length
                : ""}
          </button>
        ))}
      </div>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {tab === "Inbox" && (
        <>
          {!events.length ? (
            <div className="pf-empty">
              <Inbox />
              <strong>No updates yet</strong>
              <p>
                Watch for changes and get a note here and in Main chat.{" "}
                {!state.demo && "Try /watch, /gmail or /calendar in chat."}
              </p>
              <button className="solid" onClick={() => show("Sources")}>
                <Plus />
                Create a watch
              </button>
            </div>
          ) : (
            <>
              <div className="pf-line">
                <small>Updates also appear in Main chat</small>
                {!!unseen.length && (
                  <button disabled={busy} onClick={() => void run(() => read(unseen))}>
                    Mark all read
                  </button>
                )}
              </div>
              {events.map((j) => (
                <button
                  key={j.id}
                  className="pf-item"
                  disabled={busy}
                  onClick={() =>
                    void run(async () => {
                      if (!j.read) await read([j]);
                      open(j.id);
                    })
                  }
                >
                  <div className="pf-grow">
                    <strong>
                      {!j.read && <i className="pf-dot" />}
                      {j.prompt}
                    </strong>
                    <div className="pf-summary">{j.answer}</div>
                    <small>{when(j.created)}</small>
                  </div>
                  <ChevronRight />
                </button>
              ))}
            </>
          )}
        </>
      )}
      {tab === "Watches" && (
        <>
          <p>
            Checks every 15 minutes. The first check sets a baseline. Only changes appear in your
            inbox.
          </p>
          <button className="solid" onClick={() => show("Sources")}>
            <Plus />
            New watch
          </button>
          {watches.map((w) => {
            const Icon = icons[w.source];
            return (
              <div className="pf-item" key={w.id}>
                <Icon />
                <div className="pf-grow">
                  <strong>{names[w.source]}</strong>
                  <div>
                    {w.label ||
                      [w.url, w.query].filter(Boolean).join(" · ") ||
                      (w.source === "gmail"
                        ? "Inbox"
                        : w.source === "sample"
                          ? "Simulated calendar"
                          : "Next 7 days")}
                  </div>
                  {w.error ? (
                    <span className="pf-red">{w.error}</span>
                  ) : (
                    <small>{w.checked ? "Checked " + when(w.checked) : "Checking…"}</small>
                  )}
                  <div className="pf-actions">
                    <button
                      disabled={busy}
                      onClick={() =>
                        void run(async () => {
                          await request("watches/" + w.id, {});
                          await refresh();
                        })
                      }
                    >
                      <RefreshCw />
                      {state.demo ? "Simulate change" : "Check now"}
                    </button>
                    <button
                      disabled={busy}
                      onClick={() =>
                        void run(async () => {
                          await request("watches/" + w.id, undefined, "DELETE");
                          await refresh();
                        })
                      }
                    >
                      Stop watching
                    </button>
                  </div>
                </div>
              </div>
            );
          })}
        </>
      )}
      {tab === "Sources" && (
        <>
          <div className="pf-line">
            {((state.demo ? ["sample"] : ["web", "gmail", "calendar"]) as Source[]).map((s) => {
              const Icon = icons[s];
              return (
                <button
                  key={s}
                  aria-pressed={source === s}
                  disabled={busy}
                  onClick={() => {
                    select(s);
                    filter("");
                    address("");
                    reset();
                  }}
                >
                  <Icon />
                  {names[s]}
                </button>
              );
            })}
          </div>
          <p>
            {state.demo
              ? "Offline sample. Create a watch, then choose Simulate change."
              : web
                ? "Track text on a public, static page. Use a keyword to focus on matching passages."
                : source === "gmail"
                  ? "Read the 10 latest matching subjects, senders and dates. Blank searches your inbox."
                  : "Read up to 20 events on your primary calendar in the next 7 days."}
          </p>
          {!enabled && !state.googleConfigured ? (
            <p role="status">Google access is unavailable in this workspace.</p>
          ) : !enabled ? (
            <button className="solid" onClick={connect}>
              Connect Google
            </button>
          ) : (
            <>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  void run(async () => {
                    results(await request("sources", data));
                  });
                }}
              >
                {web && (
                  <input
                    type="url"
                    disabled={busy}
                    aria-label="Page URL"
                    placeholder="https://www.python.org/downloads/"
                    value={url}
                    onChange={(e) => {
                      address(e.target.value);
                      reset();
                    }}
                  />
                )}
                {!state.demo && (
                  <input
                    disabled={busy}
                    aria-label="Search filter"
                    maxLength={240}
                    value={query}
                    onChange={(e) => {
                      filter(e.target.value);
                      reset();
                    }}
                    placeholder={
                      web
                        ? "Optional keyword, e.g. AoE"
                        : source === "gmail"
                          ? "from:example.org"
                          : "Filter by keyword"
                    }
                  />
                )}
                <div className="pf-line">
                  <button className="pf-outline" disabled={incomplete}>
                    Preview
                  </button>
                  <button
                    type="button"
                    className="solid"
                    disabled={incomplete}
                    onClick={() =>
                      void run(async () => {
                        await request("watches", { ...data, id: id.current });
                        await refresh();
                        show("Watches");
                        reset();
                      })
                    }
                  >
                    <Bell />
                    Watch changes
                  </button>
                </div>
              </form>
              <small>
                Updates are saved in Main chat. Only send trusted excerpts to the agent. Adding to a
                draft lets you review first.
              </small>
              {preview?.length === 0 && <p>No matching items.</p>}
              {preview?.map((p, index) => (
                <div className="pf-item" key={index + "-" + p.title}>
                  <div className="pf-grow">
                    <strong>{p.title}</strong>
                    <div className="pf-text">{p.detail}</div>
                    <button onClick={() => quote(p.title + "\n" + p.detail)}>
                      <Plus />
                      Add to draft
                    </button>
                  </div>
                </div>
              ))}
            </>
          )}
        </>
      )}
      {busy && <small role="status">Working…</small>}
    </div>
  );
}

export function GoogleLink({
  state,
  job,
  request,
  refresh,
  done,
}: { state: State; job?: string; done: (msg: string) => void } & API) {
  const { busy, error, run } = useAction();
  const [confirm, ask] = useState(false);
  const redirect = state.googleRedirect;
  if (!redirect) return <p>Google is available in the hosted workspace.</p>;
  if (!state.googleConfigured)
    return (
      <p role="status">
        Google access is unavailable in this workspace. No account has been connected.
      </p>
    );
  async function connect() {
    if (!redirect || new URL(redirect).origin !== location.origin)
      throw new Error("Open Cloudfolk at its configured public URL to connect Google.");
    const res = await request("google/start", { job });
    sessionStorage.setItem(
      "cf-oauth",
      JSON.stringify({ state: res.state, hash: location.hash, job }),
    );
    location.assign(res.url);
  }
  return (
    <div className="personal google-link">
      <div className="pf-line">
        <span>
          <Mail /> Gmail
        </span>
        <span>
          <CalendarDays /> Calendar
        </span>
        <small>Read only</small>
      </div>
      {state.googleAccount && <strong>{state.googleAccount}</strong>}
      {state.google && job && (
        <button
          className="solid"
          disabled={busy}
          onClick={() =>
            void run(async () => {
              await request("google/resume/" + job, {});
              await refresh();
              done("Continuing your request…");
            })
          }
        >
          Continue request
        </button>
      )}
      {state.google ? (
        <>
          <p>
            Google is connected. Disconnecting stops Google watches and removes access. Existing
            chats and notifications stay in Cloudfolk.
          </p>
          <button
            className="pf-outline pf-red"
            disabled={busy}
            onClick={() => {
              if (!confirm) {
                ask(true);
                return;
              }
              void run(async () => {
                const result = await request("google", undefined, "DELETE");
                await refresh();
                done(
                  result.revoked
                    ? "Google disconnected."
                    : "Disconnected locally. Remove Cloudfolk access in your Google Account too.",
                );
              });
            }}
          >
            {confirm ? "Disconnect and stop Google watches" : "Disconnect Google"}
          </button>
        </>
      ) : (
        <>
          <p>
            Google grants read access to mail and events. Pi and your model can see requested mail
            headers and event details. Google credentials stay outside the sandbox.
          </p>
          {state.googleAccount && (
            <button
              className="pf-red"
              onClick={() => {
                if (!confirm) {
                  ask(true);
                  return;
                }
                void run(async () => {
                  await request("google", undefined, "DELETE");
                  await refresh();
                  done("Disconnected. You can now link a different account.");
                });
              }}
            >
              {confirm ? "Disconnect and stop Google watches" : "Switch account"}
            </button>
          )}
          {job && <small>After sign-in, Cloudfolk will continue your request in this chat.</small>}
          <button className="solid" disabled={busy} onClick={() => void run(connect)}>
            Continue with Google
          </button>
        </>
      )}
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
    </div>
  );
}
