"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { api, saveKey, teacherKey, useAction, useLive } from "@/lib/api";
import type { Reference, State } from "@/lib/types";
import { cn } from "@/lib/utils";
import { AgentsView } from "./agents";
import { AttackLab } from "./attack-lab";
import { ClassroomView } from "./classroom";
import { HistoryView } from "./history";
import { JobView } from "./job-view";
import { MemoryView } from "./memory";
import { Problem } from "./parts";
import { Tour } from "./tour";

const TABS = [
  ["class", "Class"], ["job", "Live job"], ["memory", "Memory"], ["agents", "Agents"], ["attacks", "Attack lab"], ["history", "History"],
] as const;
type Health = { public: boolean };
type Tab = (typeof TABS)[number][0];
const BRAINS = { recorded: "Recorded AI", live: "Live AI", rules: "Fixed rules" };

export function Console() {
  const [key, setKey] = useState<string | null>(null);
  useEffect(() => setKey(teacherKey()), []);
  if (key === null) return null;
  return <Desk key={key} signIn={(k) => { saveKey(k); setKey(k); }} />;
}

function Desk({ signIn }: { signIn: (key: string) => void }) {
  const [tab, setTab] = useState<Tab>("class");
  const [jobId, setJobId] = useState<number | null>(null);
  const [tour, setTour] = useState<number | null>(null);
  const { data: state, error, reload } = useLive<State>("/state", 2000);
  const { data: reference } = useLive<Reference>("/reference");
  const { data: health } = useLive<Health>("/health");
  const { busy, error: failed, run } = useAction();

  useEffect(() => {
    const read = () => {
      const asked = window.location.hash.slice(1);
      if (TABS.some(([id]) => id === asked)) setTab(asked as Tab);
      if (asked === "tour") { setTab("class"); setTour(0); }
    };
    read();
    window.addEventListener("hashchange", read);
    return () => window.removeEventListener("hashchange", read);
  }, []);

  if (error && !state) return <SignIn problem={error.status === 403 ? "" : error.message} signIn={signIn} />;
  if (!state || !reference) return <p className="p-12 text-muted-foreground" role="status">Opening the teacher’s desk…</p>;
  const act = (path: string, body = {}) => run(async () => { await api(path, body); reload(); });

  return (
    <div className={cn("min-h-screen", tour !== null && "pb-44 sm:pb-28")}>
      <header className="sticky top-0 z-40 border-b border-foreground/10 bg-background/90 backdrop-blur-xl">
        <div className="mx-auto flex max-w-[1400px] flex-wrap items-center gap-x-8 gap-y-2 px-6 py-3 lg:px-12">
          <a href="/" className="font-display text-2xl tracking-tight">Foretell</a>
          <nav aria-label="Sections" className="order-last flex w-full gap-6 overflow-x-auto [scrollbar-width:none] lg:order-none lg:w-auto lg:flex-1">
            {TABS.map(([id, name]) => (
              <a key={id} href={`#${id}`} aria-current={tab === id ? "page" : undefined}
                className={cn("whitespace-nowrap border-b py-1 text-sm transition-colors", tab === id ? "border-foreground" : "border-transparent text-foreground/70 hover:text-foreground")}>{name}</a>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-3">
            <label className="sr-only" htmlFor="brain">How agents think</label>
            <select id="brain" value={state.brain} disabled={busy} onChange={(e) => act("/brain", { brain: e.target.value })} className="h-9 border border-foreground/20 bg-card px-2 text-sm">
              {Object.entries(BRAINS).filter(([id]) => id !== "live" || !health?.public).map(([id, name]) => <option key={id} value={id}>{name}</option>)}
            </select>
            <Button size="sm" disabled={busy} onClick={() => act(state.stopped ? "/resume" : "/stop")}
              className={cn("rounded-full px-5", state.stopped ? "bg-tick hover:bg-tick/90" : "bg-pen hover:bg-pen/90")}>
              {state.stopped ? "Let them work again" : "Stop everything"}
            </Button>
          </div>
        </div>
        {state.stopped && <p role="status" className="bg-pen px-6 py-2 text-center text-sm text-background">Everything is stopped. No agent can do anything until you let them work again.</p>}
      </header>
      <main className="mx-auto max-w-[1400px] px-6 py-10 lg:px-12">
        <Problem>{failed}</Problem>
        {state.ai_problems.length > 0 && (
          <p className="mb-6 border-l-2 border-foreground/40 bg-secondary px-3 py-2 text-sm">The AI had a problem, so fixed rules did that step: {state.ai_problems.at(-1)}</p>
        )}
        {health?.public && <p className="mb-8 text-sm text-muted-foreground">This is your own private copy. Change anything: nobody else sees it, and it is deleted after you leave.</p>}
        {tab === "class" && <ClassroomView reference={reference} />}
        {tab === "job" && <JobView reference={reference} jobId={jobId ?? state.latest_job} choose={(id) => { setJobId(id); reload(); }} />}
        {tab === "memory" && <MemoryView reference={reference} />}
        {tab === "agents" && <AgentsView />}
        {tab === "attacks" && <AttackLab reference={reference} saved={health?.public ?? false} />}
        {tab === "history" && <HistoryView />}
      </main>
      <footer className="mx-auto max-w-[1400px] border-t border-foreground/10 px-6 py-6 text-xs text-muted-foreground lg:px-12">
        Made-up class, made-up students, simulated answers. {state.agents} agents, {state.history_records} records
        {state.days_moved ? `, clock moved ${state.days_moved} days` : ""}.{" "}
        {tour === null && <button type="button" className="underline underline-offset-4" onClick={() => { window.location.hash = "class"; setTour(0); }}>Take the tour</button>}
      </footer>
      {tour !== null && <Tour step={tour} go={setTour} latestJob={state.latest_job} started={(id) => { setJobId(id); reload(); }} />}
    </div>
  );
}

function SignIn({ problem, signIn }: { problem: string; signIn: (key: string) => void }) {
  const [key, setKey] = useState("");
  const { data: health, error: unreachable } = useLive<Health>("/health");
  const { error, run } = useAction();
  const asked = useRef(false);
  const visit = useCallback(() => run(async () => signIn((await api<{ key: string }>("/visit", {})).key)), [run, signIn]);
  useEffect(() => {
    if (!health?.public || asked.current) return;
    asked.current = true; // the page may draw twice, but one visitor needs one copy
    visit();
  }, [health, visit]);

  if (!health && !unreachable) return null;
  if (health?.public) {
    return (
      <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center px-6">
        <a href="/" className="font-display text-2xl">Foretell</a>
        <h1 className="mt-8 font-display text-5xl leading-none">Making your own copy</h1>
        <p className="mt-4 text-muted-foreground" role="status">A class, twelve agents and their keys, only for you. It takes a few seconds.</p>
        <Problem>{error}</Problem>
        {error && <Button className="mt-4 h-11 self-start rounded-full px-6" onClick={visit}>Try again</Button>}
      </main>
    );
  }
  return (
    <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center px-6">
      <a href="/" className="font-display text-2xl">Foretell</a>
      <h1 className="mt-8 font-display text-5xl leading-none">The teacher’s desk</h1>
      <p className="mt-4 text-muted-foreground">Paste the teacher’s key. It is printed in the terminal where you started Foretell.</p>
      <form className="mt-6 flex gap-2" onSubmit={(e) => { e.preventDefault(); signIn(key); }}>
        <label className="sr-only" htmlFor="key">Teacher’s key</label>
        <input id="key" type="password" required autoComplete="current-password" value={key} onChange={(e) => setKey(e.target.value)} className="h-11 min-w-0 flex-1 border border-foreground/20 bg-card px-3" />
        <Button type="submit" className="h-11 rounded-full px-6">Open</Button>
      </form>
      <Problem>{problem}</Problem>
    </main>
  );
}
