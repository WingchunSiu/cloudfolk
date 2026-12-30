import {
  ArrowUpRight,
  ChartColumn,
  Check,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  CircleAlert,
  Download,
  FilePenLine,
  FileText,
  Globe,
  LoaderCircle,
  Maximize2,
  Monitor,
  NotebookPen,
  Search,
  Settings2,
  Terminal,
  X,
} from "lucide-react";
import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { active, type Job } from "./chat";
import { CopyButton, RichText } from "./RichText";
import type { useWorkspace } from "./workspace";
import "./computer.css";

const WorkspaceFiles = lazy(() => import("./WorkspaceFiles"));

type Step = {
  id: number;
  tool: string;
  detail: string;
  output?: string;
  ms?: number;
  status: "running" | "done" | "error";
};
type Artifact = { path: string; content?: string; png?: string };
type Trace = {
  actions: Step[];
  count: number;
  files: Artifact[];
  frame: string | null;
  previous?: string[];
};
type Props = {
  job?: Job;
  close: () => void;
  settings: () => void;
  draft: (text: string) => void;
  request: ReturnType<typeof useWorkspace>["request"];
  visible: boolean;
  writing: boolean;
  tab: string;
  select: (tab: string) => void;
  demo: boolean;
  custom: boolean;
};
export const examples = [
  {
    icon: Globe,
    title: "Research a topic",
    body: "Use web-search --source hn 'SQLite' to find 3 Hacker News stories. Write a short Markdown brief with the exact source links to sqlite.md using workspace_write, then run show-file sqlite.md. Identify the sources as search results.",
  },
  {
    icon: ChartColumn,
    title: "Plot a weather forecast",
    body: "Fetch the next 7 days of daily high and low temperatures for San Francisco from the Open-Meteo forecast API using Python urllib. Use workspace_write to save forecast.csv. Use Python PIL to draw a polished labeled chart in forecast.png (840 × 450 pixels). Run show-file forecast.png. Cite the API and include the actual dates. If unavailable, report the error without making up data.",
  },
  {
    icon: NotebookPen,
    title: "Build a reading list",
    body: "Run web-search --source github 'personal agent' to find 5 open source projects. Use workspace_write to save their names, stars and links in reading-list.md. Then open it with show-file reading-list.md. Summarize what you found.",
  },
];

export function Computer(props: Props) {
  const { job, close, settings, demo, custom, tab, select, visible } = props;
  const live = job && active(job);
  const filesVisible = visible && tab === "Files";
  const [filesOpened, setFilesOpened] = useState(false);
  useEffect(() => {
    if (filesVisible) setFilesOpened(true);
  }, [filesVisible]);
  return (
    <div className="computer" role="region" aria-label="Agent Computer">
      <div className="pc-heading">
        <Monitor />
        Agent Computer
        {!demo && (
          <button className="icon" title="Computer settings" onClick={settings}>
            <Settings2 />
          </button>
        )}
        <button className="icon" title="Close computer" onClick={close}>
          <X />
        </button>
      </div>
      <div className="pc-status">
        <i className={live ? "pulse" : ""} />
        {tab === "Files"
          ? demo
            ? "Local workspace"
            : props.writing
              ? "Workspace in use"
              : "Shared workspace"
          : demo
            ? "Offline preview"
            : custom
              ? "Custom agent"
              : live
                ? job.status === "running"
                  ? "Running"
                  : "Pending"
                : job?.status === "inspect"
                  ? "Interrupted"
                  : job
                    ? "Recorded session"
                    : "Ready for a task"}
        <span>
          {demo
            ? "Local"
            : tab === "Files"
              ? "Modal Volume"
              : custom || job?.operation
                ? "Sandbox"
                : job?.sandboxUsed === undefined
                  ? "Modal"
                  : job.sandboxUsed
                    ? "Function + Sandbox"
                    : "Function only"}
        </span>
      </div>
      {tab !== "Files" && job && (
        <div className="pc-prompt" title={job.prompt}>
          {job.prompt}
        </div>
      )}
      <div className="pc-tabs">
        {(demo || custom ? ["Files"] : ["Activity", "Terminal", "Files"]).map((name) => (
          <button key={name} aria-pressed={tab === name} onClick={() => select(name)}>
            {name}
          </button>
        ))}
      </div>
      {(filesOpened || filesVisible) && (
        <Suspense fallback={<div className="pc-scroll">Loading files…</div>}>
          <WorkspaceFiles
            visible={filesVisible}
            busy={props.writing}
            demo={demo}
            request={props.request}
          />
        </Suspense>
      )}
      {!visible || tab === "Files" ? null : job ? (
        <Session key={job.id} job={job} request={props.request} tab={tab} />
      ) : (
        <div className="examples">
          <div className="pc-illustration">
            <Monitor />
            <Terminal />
          </div>
          <h2>Watch your agent work</h2>
          <p>
            Follow tool calls here. Shell commands start the Sandbox and can open files on its
            display.
          </p>
          {examples.map(({ icon: Icon, title, body }) => (
            <button key={title} onClick={() => props.draft(body)}>
              <Icon />
              {title}
              <ArrowUpRight />
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

function Session({ job, request, tab }: { job: Job; request: Props["request"]; tab: string }) {
  const [trace, show] = useState<Trace>();
  const [failure, fail] = useState(false);
  const [retry, again] = useState(0);
  const loaded = useRef(0);
  const fetchRef = useRef(request);
  useEffect(() => {
    fetchRef.current = request;
  });
  useEffect(() => {
    if (!job.revision) return;
    const revision = job.revision;
    fetchRef
      .current("activity/" + job.id)
      .then((data) => {
        if (revision >= loaded.current) {
          loaded.current = revision;
          show(data);
          fail(false);
        }
      })
      .catch(() => {
        if (revision > loaded.current) fail(true);
      });
  }, [job.id, job.revision, retry]);
  const live = active(job);
  const items = trace?.actions || [];
  const shell = items.filter((s) => s.tool === "bash");
  const files = trace?.files || [];
  const follow = useRef(true);
  useEffect(() => {
    follow.current = true;
  }, [tab]);
  const scroll = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (tab === "Terminal" && scroll.current && follow.current)
      scroll.current.scrollTop = scroll.current.scrollHeight;
  }, [tab, trace]);
  return (
    <>
      {failure && (
        <button className="error" onClick={() => again((n) => n + 1)}>
          Activity unavailable · Retry
        </button>
      )}
      <div
        className="pc-scroll"
        key={tab}
        ref={scroll}
        onScroll={(e) => {
          if (tab === "Terminal") {
            const el = e.currentTarget;
            follow.current = el.scrollHeight - el.clientHeight - el.scrollTop < 50;
          }
        }}
      >
        {tab === "Activity" ? (
          <>
            {trace?.frame && <Screen trace={trace} />}
            <div className="pc-label">
              {live ? "Live activity" : "Activity history"}
              <span>
                {trace?.count ?? 0} {trace?.count === 1 ? "action" : "actions"}
              </span>
            </div>
            {items.length ? (
              [...items].reverse().map((step) => <Row key={step.id} step={step} live={live} />)
            ) : (
              <p className="pc-empty">
                {live
                  ? "Waiting for the first tool call…"
                  : job.revision
                    ? "Loading activity…"
                    : "No tool calls recorded for this turn."}
              </p>
            )}
            {trace && trace.count > items.length && (
              <p className="pc-empty">Showing the last {items.length} actions.</p>
            )}
            {files.length > 0 && (
              <details className="pc-history-files">
                <summary>File previews from this turn ({files.length})</summary>
                {files.map((f) => (
                  <File key={f.path} file={f} />
                ))}
              </details>
            )}
          </>
        ) : shell.length ? (
          <div className="pc-console">
            {shell.map((s) => (
              <div key={s.id}>
                <div className="pc-cmd">
                  <b>$ </b>
                  {s.detail}
                </div>
                <pre>{s.output || (live && s.status === "running" ? "Running…" : "")}</pre>
                {s.status === "error" && <em>Command failed</em>}
              </div>
            ))}
          </div>
        ) : (
          <p className="pc-empty">No shell commands yet.</p>
        )}
      </div>
    </>
  );
}
function Row({ step: s, live }: { step: Step; live: boolean }) {
  const detail = s.detail.replace(/^cd (?:\/home\/agent|~)\/workspace\s*&&\s*/, "");
  const search = s.tool === "web_search" || (s.tool === "bash" && detail.startsWith("web-search"));
  const view = s.tool === "bash" && detail.startsWith("show-file");
  const [Icon, title] = search
    ? ([Search, "Web search"] as const)
    : s.tool === "web_fetch"
      ? ([Globe, "Read web page"] as const)
      : view
        ? ([Monitor, "Open on screen"] as const)
        : s.tool === "bash"
          ? ([Terminal, "Run command"] as const)
          : s.tool === "write"
            ? ([FilePenLine, "Write file"] as const)
            : ([FileText, s.tool] as const);
  const pending = s.status === "running";
  return (
    <details className="pc-step">
      <summary>
        <span className="pc-symbol">
          <Icon />
        </span>
        <span className="pc-details">
          <strong>{title}</strong>
          <small>{detail || s.tool}</small>
        </span>
        {s.ms !== undefined && (
          <small>{s.ms < 1000 ? s.ms + "ms" : (s.ms / 1000).toFixed(1) + "s"}</small>
        )}
        {pending && live ? (
          <LoaderCircle className="rotating" />
        ) : s.status === "done" ? (
          <Check className="good" />
        ) : (
          <CircleAlert className="bad" />
        )}
        <ChevronDown />
      </summary>
      <pre>
        {s.detail}
        {s.output && "\n\n" + s.output}
        {pending && !live && "\nNo completion received."}
      </pre>
    </details>
  );
}
function Screen({ trace }: { trace: Trace }) {
  const zoom = useRef<HTMLDialogElement>(null);
  const frames = [...(trace.previous || []), trace.frame!];
  const [index, set] = useState<number>();
  const current = Math.min(index ?? frames.length - 1, frames.length - 1);
  const src = "data:image/jpeg;base64," + frames[current];
  return (
    <div className="pc-screen">
      <button
        className="pc-image"
        title="Enlarge screen"
        aria-label="Enlarge screen"
        onClick={() => zoom.current?.showModal()}
      >
        <img src={src} alt="Sandbox display" />
        <Maximize2 />
      </button>
      <div className="pc-caption">
        Screen · View only
        {frames.length > 1 && (
          <>
            <button title="Previous screen" disabled={!current} onClick={() => set(current - 1)}>
              <ChevronLeft />
            </button>
            {current + 1} / {frames.length}
            <button
              title="Next screen"
              disabled={current === frames.length - 1}
              onClick={() => set(current === frames.length - 2 ? undefined : current + 1)}
            >
              <ChevronRight />
            </button>
          </>
        )}
      </div>
      <dialog aria-label="Sandbox display" className="pc-zoom" ref={zoom}>
        <button title="Exit enlarged screen" onClick={() => zoom.current?.close()}>
          <X />
        </button>
        <img src={src} alt="Enlarged sandbox display" />
      </dialog>
    </div>
  );
}
function File({ file }: { file: Artifact }) {
  const content = file.content ?? "";
  const src = file.png
    ? "data:image/png;base64," + file.png
    : "data:text/plain;charset=utf-8," + encodeURIComponent(content);
  return (
    <details className="pc-file" open>
      <summary>
        <FileText />
        {file.path}
        <ChevronDown />
      </summary>
      <div className="pc-file-tools">
        {!file.png && <CopyButton text={content} kind="preview" label />}
        <a download={file.png ? file.path : file.path + ".txt"} href={src}>
          <Download />
          {file.png ? "Save PNG" : "Save preview"}
        </a>
      </div>
      {file.png ? (
        <img src={src} alt={file.path} style={{ width: "100%" }} />
      ) : file.path.endsWith(".md") ? (
        <RichText text={content} />
      ) : (
        <pre>{content}</pre>
      )}
    </details>
  );
}
