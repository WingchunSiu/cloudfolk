import { MessageCircle } from "lucide-react";
import { useState } from "react";
import { type Job, MAIN, title, when } from "./chat";

type Props = {
  jobs: Job[];
  first: Map<string, Job>;
  recent: string[];
  change: (thread: string, anchor?: string) => void;
};

function snippet(j: Job, q: string) {
  const text = j.prompt + " " + (j.answer || "");
  const offset = Math.max(0, text.toLowerCase().indexOf(q.toLowerCase()) - 18);
  return (offset ? "…" : "") + text.slice(offset, offset + 110);
}

export function ChatSearch({ jobs, first, recent, change }: Props) {
  const [filter, search] = useState("");
  const query = filter.trim().toLowerCase();
  const results = query
    ? [...jobs]
        .reverse()
        .filter((j) => (j.prompt + " " + (j.answer || "")).toLowerCase().includes(query))
    : [MAIN, ...recent].flatMap((id) => first.get(id) ?? []);
  return (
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
            {title(j.thread, first.get(j.thread))}
            <small>{query ? snippet(j, query) : when(j.created)}</small>
          </span>
        </button>
      ))}
      {!results.length && <p>No matching messages.</p>}
      {results.length > 60 && (
        <small>Showing the latest 60 matches. Refine your search for older messages.</small>
      )}
    </>
  );
}
