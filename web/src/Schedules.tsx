import { Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { type Rule, when } from "./chat";

function defaultTime() {
  const d = new Date(Date.now() + 3600000);
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}

type FormProps = {
  initial: Pick<Rule, "prompt" | "daily">;
  busy: boolean;
  warn: (message: string) => void;
  save: (text: string, at: number, daily: boolean) => void;
};

export function ScheduleForm({ initial, busy, warn, save }: FormProps) {
  const [scheduleText, plan] = useState(initial.prompt);
  const [at, time] = useState(defaultTime);
  const [daily, repeat] = useState(initial.daily);

  function saveSchedule() {
    if (!scheduleText.trim()) return;
    const due = Math.floor(new Date(at).getTime() / 1000);
    if (!Number.isFinite(due) || due < Math.floor(Date.now() / 60000) * 60) {
      warn("Choose a time from this minute onward.");
      return;
    }
    save(scheduleText, due, daily);
  }
  return (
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
        <input type="datetime-local" required value={at} onChange={(e) => time(e.target.value)} />
      </label>
      <label>
        <input type="checkbox" checked={daily} onChange={(e) => repeat(e.target.checked)} /> Repeat
        every 24 hours
      </label>
      <button disabled={busy || !scheduleText.trim()} className="solid">
        {busy ? "Saving…" : "Save schedule"}
      </button>
    </form>
  );
}

type ListProps = {
  routines: Rule[];
  busy: boolean;
  create: () => void;
  change: (thread: string) => void;
  remove: (id: string) => void;
};

export function ScheduleList({ routines, busy, create, change, remove }: ListProps) {
  return (
    <>
      {!routines.length && <p>Schedule a prompt and the reply will appear in its chat.</p>}
      {routines.map((r) => (
        <div className="rule" key={r.id}>
          <button onClick={() => change(r.thread)}>
            <span>
              {r.prompt}
              <small>
                {r.next ? when(r.next) + (r.daily ? " · Daily" : " · Once") : "Triggered"}
              </small>
            </span>
          </button>
          <button title="Remove schedule" disabled={busy} onClick={() => remove(r.id)}>
            <Trash2 />
          </button>
        </div>
      ))}
      <button className="solid" onClick={create}>
        <Plus />
        New schedule
      </button>
    </>
  );
}
