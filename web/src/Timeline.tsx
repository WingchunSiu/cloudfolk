import {
  ArrowDown,
  ArrowUpLeft,
  ChevronRight,
  Clock3,
  CornerDownLeft,
  Monitor,
  NotebookPen,
  Quote,
  RefreshCw,
} from "lucide-react";
import { memo, useEffect, useLayoutEffect, useRef, useState } from "react";
import { active, type Job, MAIN, when } from "./chat";
import { Folk } from "./Meadow";
import { CopyButton, RichText } from "./RichText";

function stamp(n: number) {
  return new Date(n * 1000).toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });
}
function dateLabel(n: number) {
  const date = new Date(n * 1000),
    yesterday = new Date();
  if (date.toDateString() === yesterday.toDateString()) return "Today";
  yesterday.setDate(yesterday.getDate() - 1);
  return date.toDateString() === yesterday.toDateString()
    ? "Yesterday"
    : date.toLocaleDateString(undefined, { dateStyle: "medium" });
}
function Activity({ job }: { job: Job }) {
  const [now, set] = useState(() => Date.now());
  useEffect(() => {
    const id = setInterval(() => set(Date.now()), 1000);
    return () => clearInterval(id);
  }, []);
  const seconds = Math.max(0, Math.floor(now / 1000) - (job.started ?? job.created));
  const label =
    job.status === "sending"
      ? "Sending"
      : job.status === "queued"
        ? "Queued"
        : job.operation
          ? "Setting up your computer"
          : "Working";
  return (
    <div role="status" className="activity">
      <i />
      <i />
      <i />
      {label}
      {seconds >= 3 && (
        <span>
          {seconds < 60 ? seconds + "s" : Math.floor(seconds / 60) + "m " + (seconds % 60) + "s"}
        </span>
      )}
    </div>
  );
}
type Props = {
  jobs: Job[];
  memory?: boolean;
  connect?: (key: string) => void;
  inspect?: (id: string) => void;
  jump?: { key: string; id: string };
  retry: (j: Job) => void;
  compose: (text: string, mode: "reuse" | "quote" | "main" | "memory") => void;
};
// Draft edits should not render every Markdown turn and timestamp again.
export function Timeline({ jobs, jump, compose, retry, inspect, memory, connect }: Props) {
  const actions = useRef({ compose, retry, inspect, connect });
  useLayoutEffect(() => {
    actions.current = { compose, retry, inspect, connect };
  });
  return <History memory={memory} jobs={jobs} jump={jump} actions={actions} />;
}
const PAGE = 40;
const History = memo(function History({
  jobs,
  memory,
  jump,
  actions,
}: Pick<Props, "jobs" | "jump" | "memory"> & {
  actions: { current: Pick<Props, "compose" | "retry" | "inspect" | "connect"> };
}) {
  const [start, showFrom] = useState(() => Math.max(0, jobs.length - PAGE));
  const beforeLoad = useRef(0);
  const jumpIndex = jump ? jobs.findIndex((j) => j.id === jump.id) : -1;
  const offset = jumpIndex < 0 ? start : Math.min(jumpIndex, start);
  const retry = (j: Job) => actions.current.retry(j);
  function compose(j: Job, mode: "reuse" | "quote" | "main" | "memory") {
    if (mode === "reuse") return actions.current.compose(j.prompt, mode);
    const selection = window.getSelection();
    const body = document.getElementById("turn-" + j.id)?.querySelector(".prose");
    const selected =
      selection && body?.contains(selection.anchorNode) && body.contains(selection.focusNode)
        ? selection.toString().trim()
        : "";
    actions.current.compose(selected || j.answer!, mode);
  }
  const panel = useRef<HTMLDivElement>(null);
  const stick = useRef(true);
  const [away, showJump] = useState(false);
  const last = jobs.at(-1)!;
  const signature = jobs.map((j) => j.id + j.status + !!j.actionCount).join();
  const prev = useRef<string>("");
  const focus = useRef<string>("");
  const [flash, highlight] = useState("");
  useLayoutEffect(() => {
    const el = panel.current!;
    const target = jump && document.getElementById("turn-" + jump.id);
    if (beforeLoad.current) {
      el.scrollTop += el.scrollHeight - beforeLoad.current;
      beforeLoad.current = 0;
    } else if (jump && target && focus.current !== jump.key) {
      if (offset < start) showFrom(offset);
      focus.current = jump.key;
      target.scrollIntoView({ block: "start" });
      highlight(jump.id);
    } else if (!prev.current || (prev.current !== last.id && last.status === "sending")) {
      el.scrollTop = el.scrollHeight;
    } else if (stick.current) {
      // Stop at the start of a long answer so the reader doesn't miss its first line.
      const text = el.querySelector("article:last-child .assistant");
      if (last.answer && text && text.clientHeight > el.clientHeight - 48) {
        const dy = text.getBoundingClientRect().top - el.getBoundingClientRect().top;
        el.scrollTop += dy - 24;
      } else el.scrollTop = el.scrollHeight;
    }
    prev.current = last.id;
    stick.current = el.scrollHeight - el.scrollTop - el.clientHeight < 56;
    showJump(!stick.current);
  }, [signature, jump, offset]);
  useLayoutEffect(() => {
    const el = panel.current!;
    const resize = new ResizeObserver(() => {
      if (stick.current) el.scrollTop = el.scrollHeight;
      stick.current = el.scrollHeight - el.scrollTop - el.clientHeight < 56;
      showJump(!stick.current);
    });
    resize.observe(el);
    return () => resize.disconnect();
  }, []);
  useEffect(() => {
    if (!flash) return;
    const id = setTimeout(() => highlight(""), 1800);
    return () => clearTimeout(id);
  }, [flash]);
  return (
    <div className="feed">
      <div
        className="timeline"
        ref={panel}
        role="log"
        aria-label="Conversation"
        aria-live="off"
        onScroll={(e) => {
          const el = e.currentTarget;
          stick.current = el.scrollHeight - el.scrollTop - el.clientHeight < 56;
          showJump(!stick.current);
        }}
      >
        <div className="inner">
          {offset > 0 && (
            <button
              className="earlier"
              onClick={() => {
                beforeLoad.current = panel.current!.scrollHeight;
                showFrom(Math.max(0, offset - PAGE));
              }}
            >
              Show earlier messages
            </button>
          )}
          {jobs.slice(offset).map((j, i) => (
            <article id={"turn-" + j.id} key={j.id} className={flash === j.id ? "flash" : ""}>
              {(!i || dateLabel(jobs[offset + i - 1]!.created) !== dateLabel(j.created)) && (
                <div className="day">{dateLabel(j.created)}</div>
              )}
              {!j.notification && (
                <div className="user-message">
                  {j.schedule && (
                    <span className="scheduled">
                      <Clock3 />
                      Scheduled
                    </span>
                  )}
                  <div className="bubble" dir="auto">
                    {j.prompt}
                  </div>
                  <div className="tools">
                    {!j.operation && (
                      <button title="Reuse prompt" onClick={() => compose(j, "reuse")}>
                        <ArrowUpLeft />
                      </button>
                    )}
                    <CopyButton text={j.prompt} />
                    <time title={when(j.created)}>{stamp(j.created)}</time>
                  </div>
                </div>
              )}
              {j.status === "failed" ? (
                <div className="failed" role="alert">
                  {j.error}
                  <button onClick={() => retry(j)}>
                    <RefreshCw />
                    Retry
                  </button>
                </div>
              ) : (
                <div className="assistant">
                  <div className={"avatar" + (active(j) ? " thinking" : "")}>
                    <Folk />
                  </div>
                  <div className="answer">
                    <div className="byline">
                      {j.notification ? "Cloudfolk · Updates" : "Cloudfolk"}
                      {!!j.memoryCount && (
                        <time>
                          {j.memoryCount} {j.memoryCount === 1 ? "memory" : "memories"} used
                        </time>
                      )}
                      {j.finished && <time title={when(j.finished)}>{stamp(j.finished)}</time>}
                    </div>
                    {!j.operation && actions.current.inspect && (active(j) || !!j.revision) && (
                      <button className="pc-chip" onClick={() => actions.current.inspect?.(j.id)}>
                        <Monitor />
                        {active(j)
                          ? "Watch computer"
                          : j.status === "done"
                            ? "Worked for " +
                              Math.max(1, (j.finished ?? j.created) - (j.started ?? j.created)) +
                              "s"
                            : "View activity"}
                        {!!j.actionCount && (
                          <>
                            {" "}
                            · {j.actionCount} {j.actionCount === 1 ? "action" : "actions"}
                          </>
                        )}
                        {!!j.fileCount && (
                          <>
                            {" "}
                            · {j.fileCount} {j.fileCount === 1 ? "file" : "files"}
                          </>
                        )}
                        <ChevronRight />
                      </button>
                    )}
                    {j.notification ? (
                      <div className="notice-body">
                        <strong>{j.prompt}</strong>
                        {j.answer}
                      </div>
                    ) : j.answer ? (
                      <RichText text={j.answer} />
                    ) : j.error ? (
                      <div className="failure">
                        {j.error}
                        {j.status === "closed" && " · Reviewed"}
                      </div>
                    ) : (
                      <Activity job={j} />
                    )}
                    {j.needsGoogle && !actions.current.connect && (
                      <p className="google-offline" role="status">
                        Google access is unavailable in this workspace.
                      </p>
                    )}
                    {j.needsGoogle && actions.current.connect && (
                      <button
                        className="connect-card"
                        onClick={() => actions.current.connect?.(j.id)}
                      >
                        Connect Google <ChevronRight />
                      </button>
                    )}
                    {j.answer && (
                      <div className="tools">
                        <CopyButton text={j.answer} kind="answer" />
                        {memory && !j.notification && (
                          <button
                            title="Save selection or reply to Memory"
                            onMouseDown={(e) => e.preventDefault()}
                            onClick={() => compose(j, "memory")}
                          >
                            <NotebookPen />
                          </button>
                        )}
                        <button
                          title="Quote selection or reply"
                          onMouseDown={(e) => e.preventDefault()}
                          onClick={() => compose(j, "quote")}
                        >
                          <Quote />
                        </button>
                        {j.thread !== MAIN && !j.operation && (
                          <button
                            title="Draft a message with this selection or reply in Main chat"
                            onMouseDown={(e) => e.preventDefault()}
                            onClick={() => compose(j, "main")}
                          >
                            <CornerDownLeft />
                            Bring to main
                          </button>
                        )}
                      </div>
                    )}
                  </div>
                </div>
              )}
            </article>
          ))}
        </div>
      </div>
      {away && (
        <button
          className="jump"
          aria-label="Jump to latest"
          onClick={() =>
            panel.current?.scrollTo({
              top: panel.current.scrollHeight,
              behavior: matchMedia("(prefers-reduced-motion: reduce)").matches
                ? "instant"
                : "smooth",
            })
          }
        >
          <ArrowDown />
        </button>
      )}
    </div>
  );
});
