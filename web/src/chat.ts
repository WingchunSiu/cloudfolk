export type Job = {
  id: string;
  thread: string;
  prompt: string;
  answer?: string;
  status: "sending" | "failed" | "running" | "queued" | "done" | "inspect" | "closed";
  error?: string;
  created: number;
  started?: number;
  finished?: number;
  schedule?: string;
  operation?: string;
  memoryCount?: number;
  needsGoogle?: boolean;
  notification?: string;
  read?: boolean;
  actionCount?: number;
  fileCount?: number;
  revision?: number;
  hasScreen?: boolean;
  sandboxUsed?: boolean;
};
export type Rule = {
  id: string;
  thread: string;
  prompt: string;
  next: number | null;
  daily: boolean;
};
export type State = {
  jobs: Job[];
  routines: Rule[];
  agent: string;
  demo: boolean;
  hasHome: boolean;
  google?: boolean;
  googleRedirect?: string;
  googleConfigured?: boolean;
  googleAccount?: string;
  watches?: import("./Personal").Watch[];
};

// Each Cloudfolk deployment has one owner and its own Volume. The reserved
// thread is stable across devices, including before the first message.
export const MAIN = "00000000-0000-4000-8000-000000000001";
export function currentThread(hash = location.hash) {
  return /^#[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i.test(hash)
    ? hash.slice(1).toLowerCase()
    : MAIN;
}
export function title(thread: string, first?: Job) {
  if (thread === MAIN) return "Main chat";
  return first?.operation === "rebuild"
    ? "Computer setup"
    : first?.prompt.replace(/\s+/g, " ").slice(0, 72) || "New chat";
}
export function combine(jobs: Job[], local: Job[]) {
  const accepted = new Set(jobs.map((j) => j.id));
  return jobs.concat(local.filter((j) => !accepted.has(j.id)));
}
export function quote(text: string) {
  return (
    text
      .split("\n")
      .map((line) => "> " + line)
      .join("\n") + "\n\n"
  );
}
export const when = (n: number) =>
  new Date(n * 1000).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
export const active = (j: Job) =>
  j.status === "running" || j.status === "queued" || j.status === "sending";

export function conversations(jobs: Job[]) {
  const first = new Map<string, Job>();
  const pending = new Set<string>();
  for (const j of jobs) {
    if (!first.has(j.thread)) first.set(j.thread, j);
    if (active(j)) pending.add(j.thread);
  }
  const recent = Array.from(new Set(jobs.map((j) => j.thread).reverse())).filter(
    (id) => id !== MAIN,
  );
  return { first, pending, recent };
}

export type SourceDraft = { source: "gmail" | "calendar" | "web"; query: string; url: string };

export function personalCommand(text: string): { note: string } | SourceDraft | undefined {
  const input = text.trim();
  const memory = input.match(/^(?:\/remember(?:\s+|$)|记住[：:]\s*)([\s\S]*)$/i);
  if (memory) return { note: memory[1] ?? "" };
  const command = input.match(/^\/(watch|gmail|calendar)(?:\s+([\s\S]*))?$/i);
  if (!command) return;
  const value = command[2] ?? "";
  const source = command[1]?.toLowerCase();
  if (source === "gmail" || source === "calendar") return { source, query: value, url: "" };
  const [url, ...words] = value.split(/\s+/);
  return { source: "web", url: url ?? "", query: words.join(" ") };
}
