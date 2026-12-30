import { useEffect, useMemo, useRef, useState } from "react";
import { active, combine, type Job, type State } from "./chat";

class RequestError extends Error {
  constructor(
    public status: number,
    detail: string,
  ) {
    super(detail);
  }
}

export function useWorkspace() {
  const [state, set] = useState<State>();
  const [locked, lock] = useState(false);
  const [error, warn] = useState("");
  const [offline, offlineMode] = useState(false);
  const [local, update] = useState<Job[]>([]);
  const seq = useRef(0);
  const jobs = useMemo(() => combine(state?.jobs ?? [], local), [state, local]);
  const waiting = jobs.some(active);
  async function request(path: string, body?: unknown, method = body ? "POST" : "GET") {
    const res = await fetch("/api/" + path, {
      method,
      headers: {
        Authorization: "Bearer " + (sessionStorage.getItem("cf-token") || ""),
        "Content-Type": "application/json",
      },
      body: body ? JSON.stringify(body) : undefined,
      cache: "no-store",
      signal: AbortSignal.timeout(90000),
    });
    if (res.status === 401) {
      ++seq.current;
      lock(true);
      set(undefined);
      throw new RequestError(
        401,
        sessionStorage.getItem("cf-token")
          ? "That access token was rejected."
          : "Enter your Cloudfolk access token.",
      );
    }
    if (!res.ok) {
      const r = await res.json().catch(() => null);
      throw new RequestError(
        res.status,
        typeof r?.detail === "string" ? r.detail : "Request failed. Check your input or try again.",
      );
    }
    return res.json();
  }
  async function refresh() {
    const n = ++seq.current;
    try {
      const data: State = await request("state");
      if (n !== seq.current) return;
      offlineMode(false);
      set(data);
      update((prev) =>
        prev.length ? prev.filter((j) => !data.jobs.some((a) => a.id === j.id)) : prev,
      );
    } catch (e) {
      if (e instanceof RequestError && e.status === 401) warn(e.message);
      else if (n === seq.current) offlineMode(true);
    }
  }
  useEffect(() => {
    if (locked) return;
    let cancelled = false;
    let id: number;
    const poll = async () => {
      if (!document.hidden) await refresh();
      if (!cancelled) id = window.setTimeout(poll, offline ? 3500 : waiting ? 1250 : 20000);
    };
    void poll();
    const focus = () => {
      if (!document.hidden) void refresh();
    };
    document.addEventListener("visibilitychange", focus);
    return () => {
      cancelled = true;
      clearTimeout(id);
      document.removeEventListener("visibilitychange", focus);
    };
  }, [waiting, locked, offline]);
  async function send(j: Job) {
    update((prev) => [
      ...prev.filter((a) => a.id !== j.id),
      { ...j, status: "sending", error: undefined },
    ]);
    const { id, prompt, thread } = j;
    try {
      const saved: Job = await request("messages", { id, prompt, thread });
      update((prev) => prev.map((a) => (a.id === id ? saved : a)));
    } catch (e) {
      const message =
        e instanceof RequestError
          ? e.message
          : "Delivery unconfirmed. Retry with the same message ID.";
      update((prev) =>
        prev.map((a) => (a.id === id ? { ...j, status: "failed", error: message } : a)),
      );
    }
    await refresh();
  }
  return { state, jobs, locked, lock, error, warn, offline, request, refresh, send };
}
