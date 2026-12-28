"use client";

import { useCallback, useEffect, useRef, useState } from "react";

const STORED = "foretell-teacher-key";

/** The key arrives after # in the address, so it is never sent to a server log. */
export function teacherKey(): string {
  const given = new URLSearchParams(window.location.hash.slice(1)).get("key");
  if (given) {
    window.sessionStorage.setItem(STORED, given);
    window.history.replaceState(null, "", window.location.pathname);
  }
  return window.sessionStorage.getItem(STORED) ?? "";
}

export function saveKey(key: string) {
  window.sessionStorage.setItem(STORED, key.trim());
}

export class ApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
  }
}

export async function api<T>(path: string, body?: unknown): Promise<T> {
  let reply: Response;
  try {
    reply = await fetch(`/api${path}`, {
      method: body === undefined ? "GET" : "POST",
      headers: { "X-Teacher-Key": teacherKey(), "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError("Foretell isn't running. Start it with: foretell serve", 0);
  }
  const data = await reply.json().catch(() => ({}));
  if (!reply.ok) throw new ApiError(data.message ?? "Something went wrong.", reply.status);
  return data as T;
}

/** Loads a path, and loads it again every `every` milliseconds. */
export function useLive<T>(path: string | null, every = 0) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const current = useRef(path);
  current.current = path;

  const load = useCallback(async () => {
    if (!path) return;
    try {
      const fresh = await api<T>(path);
      if (current.current !== path) return;
      setData(fresh);
      setError(null);
    } catch (problem) {
      if (current.current === path) setError(problem as ApiError);
    }
  }, [path]);

  useEffect(() => {
    setData(null);
    setError(null);
    load();
    if (!every) return;
    const timer = setInterval(() => document.hidden || load(), every);
    return () => clearInterval(timer);
  }, [load, every]);

  return { data, error, reload: load };
}

/** Runs a teacher action and keeps its error message next to the button. */
export function useAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const run = useCallback(async (action: () => Promise<unknown>) => {
    setBusy(true);
    setError("");
    try {
      await action();
    } catch (problem) {
      setError((problem as Error).message);
    } finally {
      setBusy(false);
    }
  }, []);
  return { busy, error, run };
}
