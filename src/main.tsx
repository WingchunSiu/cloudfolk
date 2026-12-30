import {
  AlarmClock,
  ArrowUp,
  Bell,
  CalendarClock,
  ChevronRight,
  Clock3,
  Cloud,
  House,
  Info,
  LogOut,
  Menu,
  MessageCircle,
  Monitor,
  NotebookPen,
  PanelLeft,
  Plug,
  Plus,
  Search,
  Sparkles,
  SquarePen,
  Trash2,
  X,
} from "lucide-react";
import { lazy, Suspense, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource/geist-sans/400.css";
import "@fontsource/geist-sans/500.css";
import "@fontsource/geist-sans/600.css";
import { Computer, examples } from "./Computer";
import {
  conversations,
  currentThread,
  type Job,
  MAIN,
  personalCommand,
  quote,
  title,
  when,
} from "./chat";
import { Folk, Meadow } from "./Meadow";
import "./personal.css";
import { Timeline } from "./Timeline";
import { useWorkspace } from "./workspace";
import "./styles.css";

const GoogleLink = lazy(() =>
  import("./Personal").then((module) => ({ default: module.GoogleLink })),
);
const callback =
  location.pathname === "/google/callback" ? new URLSearchParams(location.search) : null;
const oauth = callback ? JSON.parse(sessionStorage.getItem("cf-oauth") || "null") : null;
if (callback) {
  sessionStorage.removeItem("cf-oauth");
  history.replaceState(null, "", "/" + (oauth?.hash || ""));
}
const Memory = lazy(() => import("./Personal").then((module) => ({ default: module.Memory })));
const Updates = lazy(() => import("./Personal").then((module) => ({ default: module.Updates })));
const uuid = () => crypto.randomUUID();
const mobile = () => matchMedia("(max-width: 779px)").matches;
function defaultTime() {
  const d = new Date(Date.now() + 3600000);
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}
type Panel =
  | "google"
  | "memory"
  | "updates"
  | "schedule"
  | "list"
  | "search"
  | "review"
  | "computer"
  | "context";
const headings: Record<Panel, string> = {
  google: "Google connection",
  memory: "Memory",
  updates: "Updates",
  schedule: "Schedule a message",
  list: "Schedules",
  review: "Review interruption",
  computer: "Cloud computer",
  search: "Search chats",
  context: "Chat context",
};
const shortcuts =
  typeof navigator !== "undefined" && /Mac/.test(navigator.platform) ? "⌘" : "Ctrl ";
function App() {
  const {
    state,
    jobs: all,
    locked,
    lock,
    error,
    warn,
    offline,
    request,
    refresh,
    send,
  } = useWorkspace();
  const [token, enter] = useState("");
  const [thread, select] = useState(currentThread);
  const [jump, target] = useState<{ key: string; id: string }>();
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const draft = drafts[thread] || "";
  const [computer, openComputer] = useState(
    () => new URLSearchParams(location.search).get("computer") === "1",
  );
  const [computerTab, selectComputerTab] = useState("Activity");
  const [selected, pin] = useState<string>();
  function watch(id?: string) {
    if (id) selectComputerTab("Activity");
    pin(id);
    openComputer(true);
    if (matchMedia("(max-width: 1199px)").matches) toggle(false);
  }
  function closeComputer() {
    openComputer(false);
    pin(undefined);
  }
  function draftExample(text: string) {
    compose(text, "reuse");
    if (!mobile()) watch();
    else closeComputer();
  }
  const [panel, show] = useState<Panel | null>(null);
  const [resume, continueJob] = useState<string>();
  function connect(key?: string) {
    continueJob(key);
    show("google");
  }
  const [sourceDraft, prepare] = useState<import("./chat").SourceDraft>();
  const [snippetText, remember] = useState("");
  const [filter, search] = useState("");
  const [scheduleText, plan] = useState("");
  const [at, time] = useState(defaultTime);
  const [daily, repeat] = useState(false);
  const [compact, setCompact] = useState(mobile);
  const [side, toggle] = useState(
    () => !mobile() && !(computer && matchMedia("(max-width: 1199px)").matches),
  );
  const [busy, sending] = useState(false);
  const [limit, notice] = useState("");
  useEffect(() => {
    if (!callback) return;
    if (!oauth?.state || oauth.state !== callback.get("state")) {
      warn("Sign-in could not be verified. Start again from Cloudfolk.");
      return;
    }
    notice("Completing Google sign-in…");
    void request("google/finish", { state: oauth.state, code: callback.get("code") || "" })
      .then(async () => {
        await refresh();
        notice(oauth.job ? "Google connected. Continuing your request…" : "Google connected.");
      })
      .catch((e) => {
        notice("");
        warn(e.message);
      });
  }, []);
  const box = useRef<HTMLTextAreaElement>(null);
  const dialog = useRef<HTMLDialogElement>(null);
  const jobId = useRef("");
  const fromTop = useRef<number | null>(null);
  const jobs = useMemo(() => all.filter((j) => j.thread === thread), [all, thread]);
  const pendingAuth = useRef<string | undefined>(undefined);
  useEffect(() => {
    const last = jobs.at(-1);
    if (!last || !state?.googleConfigured) return;
    if (last.status === "sending" || last.status === "queued" || last.status === "running")
      pendingAuth.current = last.id;
    else if (last.id === pendingAuth.current && last.needsGoogle && !panel && !document.hidden) {
      pendingAuth.current = undefined;
      connect(last.id);
    }
  }, [jobs, state?.googleConfigured, panel]);
  const computerJob =
    jobs.find((j) => j.id === selected) ??
    jobs.find((j) => j.status === "running" && !j.operation) ??
    jobs.findLast((j) => !j.operation);
  const { first, pending, recent } = useMemo(() => conversations(all), [all]);
  const label = (id: string) => title(id, first.get(id));
  const main = thread === MAIN;
  const running = pending.size > 0;
  const blocked = all.find((j) => j.status === "inspect");
  const currentTitle = label(thread);
  function update(text: string, id = thread) {
    setDrafts((prev) => ({ ...prev, [id]: text }));
  }
  function change(id: string, anchor?: string) {
    if (currentThread() !== id)
      history.pushState(null, "", id === MAIN ? location.pathname + location.search : "#" + id);
    pin(undefined);
    if (mobile()) closeComputer();
    select(id);
    target(anchor ? { key: uuid(), id: anchor } : undefined);
    show(null);
    warn("");
    notice("");
    if (mobile()) toggle(false);
  }
  function openSearch() {
    search("");
    show("search");
  }
  function openSchedule(value = "", recur = false) {
    plan(value);
    time(defaultTime());
    repeat(recur);
    jobId.current = uuid();
    show("schedule");
  }
  useEffect(() => {
    function go() {
      warn("");
      notice("");
      pin(undefined);
      if (mobile()) closeComputer();
      select(currentThread());
      target(undefined);
      show(null);
      if (mobile()) toggle(false);
    }
    function resize() {
      setCompact(mobile());
      toggle(!mobile() && !(computer && matchMedia("(max-width: 1199px)").matches));
    }
    function key(e: KeyboardEvent) {
      if (e.isComposing) return;
      if (e.key === "Escape" && !document.querySelector("dialog[open]")) {
        closeComputer();
        if (mobile()) toggle(false);
      }
      if (document.querySelector("dialog[open]")) return;
      if (!state || dialog.current?.open || !(e.metaKey || e.ctrlKey)) return;
      if (e.key.toLowerCase() === "k") {
        e.preventDefault();
        openSearch();
      }
      if (e.shiftKey && e.key.toLowerCase() === "o") {
        e.preventDefault();
        change(uuid());
        focus();
      }
    }
    const width = matchMedia("(max-width: 779px)");
    const mid = matchMedia("(max-width: 1199px)");
    function adapt() {
      if (computer) toggle(!mid.matches);
    }
    mid.addEventListener("change", adapt);
    width.addEventListener("change", resize);
    window.addEventListener("hashchange", go);
    window.addEventListener("keydown", key);
    return () => {
      mid.removeEventListener("change", adapt);
      width.removeEventListener("change", resize);
      window.removeEventListener("hashchange", go);
      window.removeEventListener("keydown", key);
    };
  }, [!!state, computer]);
  useEffect(() => {
    document.title = currentTitle + " · Cloudfolk";
  }, [currentTitle]);
  useLayoutEffect(() => {
    if (panel && dialog.current) {
      if (!dialog.current.open) dialog.current.showModal();
      dialog.current.querySelector<HTMLElement>("input, textarea")?.focus();
    } else dialog.current?.close();
  }, [panel]);
  useLayoutEffect(() => {
    const el = box.current;
    if (!el) return;
    function size(input: HTMLTextAreaElement) {
      const y = input.scrollTop;
      input.style.height = "auto";
      input.style.height = Math.ceil(input.scrollHeight) + "px";
      input.scrollTop = y;
    }
    size(el);
    if (fromTop.current !== null && el.form) {
      const dy = fromTop.current - el.form.getBoundingClientRect().top;
      fromTop.current = null;
      el.form.animate([{ transform: "translateY(" + dy + "px)" }, { transform: "translateY(0)" }], {
        duration: 300,
        easing: "cubic-bezier(.18,.78,.22,1)",
      });
    }
    let width = el.clientWidth;
    const observer = new ResizeObserver(() => {
      if (width !== el.clientWidth) {
        width = el.clientWidth;
        size(el);
      }
    });
    observer.observe(el);
    return () => observer.disconnect();
  }, [thread, draft, !!state, jobs.length]);
  function focus() {
    requestAnimationFrame(() => box.current?.focus({ preventScroll: true }));
  }
  function compose(text: string, mode: "reuse" | "quote" | "main" | "memory") {
    if (mode === "memory") {
      remember(text);
      show("memory");
      return;
    }
    const destination = mode === "main" ? MAIN : thread;
    const existing = drafts[destination] || "";
    const addition = mode === "reuse" ? text : quote(text);
    const combined = (existing ? existing + "\n\n" : "") + addition;
    if (combined.length > 8000) {
      warn("That would exceed 8,000 characters. Copy just the part you want to include.");
      return;
    }
    if (!main && mode === "main") {
      change(MAIN);
      notice("Added to Main chat. Review before sending.");
    }
    update(combined, destination);
    focus();
    requestAnimationFrame(() => {
      const el = box.current;
      if (el) {
        el.setSelectionRange(combined.length, combined.length);
        el.scrollTop = el.scrollHeight;
      }
    });
  }
  async function mutate(fn: () => Promise<unknown>, next: Panel | null = null) {
    if (busy) return;
    sending(true);
    warn("");
    try {
      await fn();
      await refresh();
      show((current) => (current === panel ? next : current));
    } catch (e) {
      warn((e as Error).message);
    } finally {
      sending(false);
    }
  }
  function submit() {
    if (!draft.trim()) return;
    const command = personalCommand(draft);
    if (command) {
      if (!state?.watches) {
        warn("This workspace needs an update to use personal commands.");
        return;
      }
      if ("note" in command) {
        remember(command.note);
        show("memory");
      } else {
        if (state.demo) {
          warn("Web and Google sources need the cloud app. Try a sample in Updates.");
          return;
        }
        prepare(command);
        show("updates");
      }
      warn("");
      update("");
      return;
    }
    if (
      !jobs.length &&
      box.current?.form &&
      !matchMedia("(prefers-reduced-motion: reduce)").matches
    ) {
      fromTop.current = box.current.form.getBoundingClientRect().top;
    }
    pin(undefined);
    void send({
      id: uuid(),
      thread,
      prompt: draft.trim(),
      created: Math.floor(Date.now() / 1000),
      status: "sending",
    });
    update("");
    notice("");
    warn("");
    target(undefined);
    focus();
  }
  function saveSchedule() {
    if (!scheduleText.trim()) return;
    const due = Math.floor(new Date(at).getTime() / 1000);
    if (!Number.isFinite(due) || due < Math.floor(Date.now() / 60000) * 60) {
      warn("Choose a time from this minute onward.");
      return;
    }
    void mutate(async () => {
      await request("schedules", {
        id: jobId.current,
        prompt: scheduleText.trim(),
        thread,
        at: due,
        daily,
      });
      if (draft === scheduleText) update("");
    }, "list");
  }
  if (!state)
    return (
      <main className="login">
        <Folk />
        <h1>Cloudfolk</h1>
        {locked ? (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              sessionStorage.setItem("cf-token", token.trim());
              enter("");
              warn("");
              lock(false);
            }}
          >
            <input
              aria-label="Access token"
              type="password"
              required
              placeholder="Access token"
              value={token}
              onChange={(e) => enter(e.target.value)}
            />
            {error && <small role="status">{error}</small>}
            <button className="solid">Sign in</button>
          </form>
        ) : (
          <p>{error || (offline ? "Connection lost. Retrying…" : "Opening your workspace…")}</p>
        )}
      </main>
    );
  const unsent = Object.keys(drafts)
    .filter((id) => id !== MAIN && !first.has(id) && drafts[id]?.trim())
    .reverse();
  const query = filter.trim().toLowerCase();
  const results =
    panel !== "search"
      ? []
      : query
        ? [...all]
            .reverse()
            .filter((j) => (j.prompt + " " + (j.answer || "")).toLowerCase().includes(query))
        : [MAIN, ...recent].flatMap((id) => first.get(id) ?? []);
  const unread = all.filter((j) => j.notification && !j.read).length;
  const scheduled = state.routines.filter((r) => r.next).length;
  const chatLink = (id: string) => {
    const waiting = pending.has(id);
    const name = !first.has(id) && id !== MAIN ? drafts[id] : label(id);
    return (
      <button
        key={id}
        aria-current={thread === id ? "page" : undefined}
        title={name}
        onClick={() => change(id)}
      >
        {id === MAIN ? <House /> : <MessageCircle />}
        <span>{name}</span>
        {drafts[id]?.trim() && !waiting && <small className="draft-tag">Draft</small>}
        {waiting && <i className="pending-dot" aria-label="In progress" />}
      </button>
    );
  };
  return (
    <div className={"app" + (computer ? " pc-open" : "")}>
      {side && (
        <button className="shade" aria-label="Close sidebar" onClick={() => toggle(false)} />
      )}
      <aside className={side ? "visible" : ""} inert={!side}>
        <div className="brand">
          <Folk />
          Cloudfolk
          <button className="icon" title="Hide sidebar" onClick={() => toggle(false)}>
            <PanelLeft />
          </button>
        </div>
        <nav>
          <button
            className="new"
            title="New chat"
            onClick={() => {
              change(uuid());
              focus();
            }}
          >
            <SquarePen />
            New chat<kbd>{shortcuts}⇧O</kbd>
          </button>
          {chatLink(MAIN)}
          <button onClick={openSearch}>
            <Search />
            Search chats<kbd>{shortcuts}K</kbd>
          </button>
          {state.watches && (
            <>
              <button
                onClick={() => {
                  prepare(undefined);
                  show("updates");
                }}
              >
                <Bell /> Updates {unread > 0 && <small>{unread}</small>}
              </button>
              <button
                onClick={() => {
                  remember("");
                  show("memory");
                }}
              >
                <NotebookPen /> Memory
              </button>
            </>
          )}
          {state.googleConfigured && state.googleRedirect && (
            <button onClick={() => connect()}>
              <Plug />
              {state.google ? "Google connected" : "Connect Google"}
            </button>
          )}
          <button onClick={() => show("list")}>
            <CalendarClock />
            Schedules{scheduled > 0 && <small>{scheduled}</small>}
          </button>
          <button onClick={() => watch()}>
            <Cloud />
            Computer
          </button>
        </nav>
        <div className="recent">
          <label>Recent</label>
          {unsent.map(chatLink)}
          {recent.map(chatLink)}
          {!recent.length && !unsent.length && <p>New chats will appear here.</p>}
        </div>
        <footer>
          <div className="tile">
            <Cloud />
          </div>
          <div>
            {state.demo ? "Local demo" : "Personal workspace"}
            <small>{state.demo ? "No model connected" : state.agent + " · Modal"}</small>
          </div>
          {!state.demo && sessionStorage.getItem("cf-token") && (
            <button
              className="icon"
              title="Sign out"
              onClick={() => {
                sessionStorage.removeItem("cf-token");
                location.reload();
              }}
            >
              <LogOut />
            </button>
          )}
        </footer>
      </aside>
      <main inert={(side || computer) && compact}>
        <header>
          {(!side || compact) && (
            <button
              className="icon"
              title="Show sidebar"
              onClick={() => {
                if (matchMedia("(max-width: 1199px)").matches) closeComputer();
                toggle(true);
              }}
            >
              <Menu />
            </button>
          )}
          <button
            className="context"
            title="Chat context"
            aria-haspopup="dialog"
            onClick={() => show("context")}
          >
            <span>{currentTitle}</span>
            <Info />
          </button>
          <button
            className="pc-toggle"
            title="Agent Computer"
            aria-label="Agent Computer"
            aria-expanded={computer}
            onClick={() => (computer ? closeComputer() : watch())}
          >
            <Monitor />
            <span>Computer</span>
            {pending.has(thread) && <i className="pending-dot" />}
          </button>
          <button
            className="icon"
            title="Start a new chat"
            onClick={() => {
              change(uuid());
              focus();
            }}
          >
            <SquarePen />
          </button>
        </header>
        {offline && (
          <div role="status" className="warning">
            Connection lost. Reconnecting…
          </div>
        )}
        {blocked && (
          <button className="warning" onClick={() => show("review")}>
            An interrupted task needs review <ChevronRight />
          </button>
        )}
        <section className={jobs.length ? "conversation" : "welcome"}>
          {jobs.length ? (
            <Timeline
              connect={state.googleConfigured && state.googleRedirect ? connect : undefined}
              memory={!!state.watches}
              key={thread}
              jobs={jobs}
              jump={jump}
              retry={send}
              compose={compose}
              inspect={!state.demo && state.agent === "Pi" ? watch : undefined}
            />
          ) : (
            <div className="inner intro" key={thread}>
              <Meadow />
              <h1>{main ? "What’s on your mind?" : "Start a new chat"}</h1>
              {!main && <p>Separate conversation, same workspace.</p>}
            </div>
          )}
          <div className="inner dock">
            {(error || limit) && !panel && (
              <div role="status" className={error ? "error" : "hint"}>
                {error || limit}
                <button
                  className="icon"
                  title="Dismiss"
                  onClick={() => {
                    warn("");
                    notice("");
                  }}
                >
                  <X />
                </button>
              </div>
            )}
            <form
              className="compose"
              onSubmit={(e) => {
                e.preventDefault();
                submit();
              }}
            >
              <textarea
                dir="auto"
                rows={1}
                aria-label="Message Cloudfolk"
                placeholder={main ? "Message Cloudfolk…" : "Ask about a new topic…"}
                ref={box}
                maxLength={8000}
                value={draft}
                onChange={(e) => update(e.target.value)}
                onKeyDown={(e) => {
                  if (
                    e.key === "Enter" &&
                    !e.shiftKey &&
                    !e.nativeEvent.isComposing &&
                    e.keyCode !== 229
                  ) {
                    e.preventDefault();
                    submit();
                  }
                }}
              />
              <div className="actions">
                <button
                  type="button"
                  title="Schedule this prompt"
                  onClick={() => openSchedule(draft)}
                >
                  <AlarmClock />
                  Schedule
                </button>
                <span>{draft.length >= 7400 ? draft.length + " / 8000" : state.agent}</span>
                <button
                  className="send"
                  aria-label="Send message"
                  title="Send message"
                  disabled={!draft.trim()}
                >
                  <ArrowUp />
                </button>
              </div>
            </form>
            {!jobs.length ? (
              <div className="ideas">
                <button
                  onClick={() =>
                    compose("Help me plan my day. First, ask about my priorities.", "reuse")
                  }
                >
                  <Sparkles />
                  Plan my day
                </button>
                {!state.demo &&
                  state.agent === "Pi" &&
                  examples.slice(0, 2).map(({ icon: Icon, title, body }) => (
                    <button key={title} onClick={() => draftExample(body)}>
                      <Icon />
                      {title}
                    </button>
                  ))}
                <button
                  onClick={() =>
                    openSchedule(
                      "Help me reflect on what I finished today and plan tomorrow.",
                      true,
                    )
                  }
                >
                  <Clock3 />
                  Daily check-in
                </button>
              </div>
            ) : (
              <small className="note">
                {state.demo
                  ? "Offline preview · Simulated replies"
                  : main
                    ? "Main chat · Shared workspace"
                    : "Separate chat · Shared workspace"}
              </small>
            )}
          </div>
        </section>
      </main>
      <div className="pc-drawer" inert={!computer}>
        <Computer
          visible={computer}
          writing={all.some((j) => j.status === "running" || j.status === "inspect")}
          tab={state.demo || state.agent !== "Pi" ? "Files" : computerTab}
          select={selectComputerTab}
          job={computerJob}
          request={request}
          close={closeComputer}
          draft={draftExample}
          demo={state.demo}
          custom={state.agent !== "Pi"}
          settings={() => {
            jobId.current = uuid();
            show("computer");
          }}
        />
      </div>
      <dialog
        ref={dialog}
        aria-labelledby="dialog-title"
        onCancel={() => show(null)}
        onClick={(e) => {
          if (e.target === dialog.current) {
            const r = e.currentTarget.getBoundingClientRect();
            if (
              e.clientX < r.left ||
              e.clientX > r.right ||
              e.clientY < r.top ||
              e.clientY > r.bottom
            )
              show(null);
          }
        }}
      >
        <div className="row">
          <h2 id="dialog-title">{headings[panel || "list"]}</h2>
          <button className="icon" onClick={() => show(null)} title="Close">
            <X />
          </button>
        </div>
        <Suspense fallback={<p role="status">Loading…</p>}>
          {panel === "google" && (
            <GoogleLink
              state={state}
              job={resume}
              request={request}
              refresh={refresh}
              done={(msg) => {
                show(null);
                notice(msg);
              }}
            />
          )}
          {panel === "memory" && <Memory initial={snippetText} request={request} />}
          {panel === "updates" && (
            <Updates
              connect={() => connect()}
              initial={sourceDraft}
              state={state}
              request={request}
              refresh={refresh}
              quote={(text) => {
                show(null);
                if (mobile()) toggle(false);
                compose(text, "quote");
              }}
              open={(key) => change(MAIN, key)}
            />
          )}
        </Suspense>
        {panel === "context" && (
          <>
            <p>
              {main
                ? "Main chat opens by default. Return here to continue your ongoing conversation."
                : "This chat has its own conversation history. Use Bring to main on a reply to draft a follow-up there."}
            </p>
            <p>
              Chats share the same workspace files. Prior conversations are not automatically
              included in a new chat.{" "}
              {state.watches && "Pinned and matching notes from Memory are included across chats."}
            </p>
            <button className="solid" onClick={() => change(main ? uuid() : MAIN)}>
              {main ? "Start a separate chat" : "Go to main chat"}
            </button>
          </>
        )}
        {panel === "search" && (
          <>
            <input
              type="search"
              aria-label="Search messages and replies"
              placeholder="Search messages and replies"
              value={filter}
              onChange={(e) => search(e.target.value)}
            />
            {results.slice(0, 60).map((j) => (
              <button
                className="result"
                key={j.id}
                onClick={() => change(j.thread, query ? j.id : undefined)}
              >
                <MessageCircle />
                <span>
                  {label(j.thread)}
                  <small>{query ? snippet(j, query) : when(j.created)}</small>
                </span>
              </button>
            ))}
            {!results.length && <p>No matching messages.</p>}
            {results.length > 60 && (
              <small>Showing the latest 60 matches. Refine your search for older messages.</small>
            )}
          </>
        )}
        {panel === "computer" && (
          <>
            <p>
              {state.hasHome
                ? "Rebuilding discards system changes, processes and files outside /home/agent. Chats and synced files are preserved."
                : state.agent === "Pi"
                  ? "Chat and file editing work without a Sandbox. The first shell command starts one automatically."
                  : "Create the computer now or let Cloudfolk set it up with your first message."}
            </p>
            {(running || blocked) && <p>Finish or review pending work first.</p>}
            <button
              className="solid"
              disabled={busy || running || !!blocked}
              onClick={() => {
                const id = jobId.current;
                void mutate(async () => {
                  await request("computer/" + id, {});
                  change(id);
                });
              }}
            >
              {state.hasHome ? "Rebuild and discard system changes" : "Create computer"}
            </button>
          </>
        )}
        {panel === "schedule" && (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              saveSchedule();
            }}
          >
            <textarea
              required
              placeholder="What should Cloudfolk do?"
              aria-label="Scheduled message"
              maxLength={8000}
              value={scheduleText}
              onChange={(e) => plan(e.target.value)}
            />
            <label>
              First run · local time
              <input
                type="datetime-local"
                required
                value={at}
                onChange={(e) => time(e.target.value)}
              />
            </label>
            <label>
              <input type="checkbox" checked={daily} onChange={(e) => repeat(e.target.checked)} />{" "}
              Repeat every 24 hours
            </label>
            <button disabled={busy || !scheduleText.trim()} className="solid">
              {busy ? "Saving…" : "Save schedule"}
            </button>
          </form>
        )}
        {panel === "list" && (
          <>
            {!state.routines.length && (
              <p>Schedule a prompt and the reply will appear in its chat.</p>
            )}
            {state.routines.map((r) => (
              <div className="rule" key={r.id}>
                <button onClick={() => change(r.thread)}>
                  <span>
                    {r.prompt}
                    <small>
                      {r.next ? when(r.next) + (r.daily ? " · Daily" : " · Once") : "Triggered"}
                    </small>
                  </span>
                </button>
                <button
                  title="Remove schedule"
                  disabled={busy}
                  onClick={() =>
                    mutate(() => request("schedules/" + r.id, undefined, "DELETE"), "list")
                  }
                >
                  <Trash2 />
                </button>
              </div>
            ))}
            <button
              className="solid"
              onClick={() => {
                openSchedule();
              }}
            >
              <Plus />
              New schedule
            </button>
          </>
        )}
        {panel === "review" && blocked && (
          <>
            <p>{blocked.prompt}</p>
            <p>
              {blocked.error} Confirm the agent has stopped and check for side effects. This message
              will stay closed without a retry.
            </p>
            <button
              disabled={busy}
              className="solid"
              onClick={() => mutate(() => request("review/" + blocked.id, {}))}
            >
              I’ve checked · Continue queue
            </button>
          </>
        )}
        {panel && error && <p className="error">{error}</p>}
      </dialog>
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
function snippet(j: Job, q: string) {
  const text = j.prompt + " " + (j.answer || "");
  const offset = Math.max(0, text.toLowerCase().indexOf(q.toLowerCase()) - 18);
  return (offset ? "…" : "") + text.slice(offset, offset + 110);
}
