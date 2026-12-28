"use client";

import { ArrowRight, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { api, useAction, useLive } from "@/lib/api";
import type { Job } from "@/lib/types";

type Stop = { tab: string; title: string; text: string; ready?: (job: Job | null) => boolean; wait?: string };

const STOPS: Stop[] = [
  { tab: "class", title: "A class is stuck", text: "The orange marks are wrong answers. Agents from different owners will find out why, and have to prove it." },
  { tab: "job", title: "Agents find each other", text: "A Finder makes a claim. The network picks a Challenger with another owner. Both lock what each student will write next.",
    ready: (job) => !!job?.claims.some((c) => c.body.total), wait: "Waiting for the first exam…" },
  { tab: "job", title: "Then the students answer", text: "Every locked prediction sits next to what the student wrote. A claim that misses is marked wrong and costs its author trust.",
    ready: (job) => job?.state === "WAITING_FOR_TEACHER" || job?.state === "DONE" || job?.state === "CLOSED", wait: "Agents are still working…" },
  { tab: "job", title: "You decide", text: "The lesson for Monday is here, with every answer key checked by code. Approve it or send it back. No agent can do that for you." },
  { tab: "attacks", title: "Now try to cheat", text: "Press “Attack” on any card, then “Attack with the defence off” to see what the defence was stopping." },
  { tab: "agents", title: "Stop any of them", text: "Take away an agent’s key and its work is marked. “Stop everything” at the top halts the whole network at once." },
];

export function Tour({ step, go, latestJob, started }: {
  step: number; go: (step: number | null) => void; latestJob: number | null; started: (id: number) => void;
}) {
  const { data: job } = useLive<Job>(latestJob ? `/jobs/${latestJob}` : null, 1200);
  const { busy, error, run } = useAction();
  const stop = STOPS[step];
  const waiting = stop.ready ? !stop.ready(job) : false;
  const last = step === STOPS.length - 1;
  const move = (to: number) => { window.location.hash = STOPS[to].tab; window.scrollTo({ top: 0 }); go(to); };
  const next = () => {
    if (last) return go(null);
    if (step === 2) {
      go(3);
      return document.getElementById("plan")?.scrollIntoView({ behavior: "smooth" });
    }
    if (step > 0) return move(step + 1);
    return run(async () => { started((await api<{ id: number }>("/jobs", { class_ref: "7B", topic: "add_unlike" })).id); move(1); });
  };
  return (
    <aside aria-label="Tour" className="fixed inset-x-0 bottom-0 z-50 border-t border-background/20 bg-foreground text-background">
      <div className="mx-auto flex max-w-[1400px] flex-col gap-3 px-6 py-4 pr-14 sm:flex-row sm:items-center sm:gap-8 lg:px-12 lg:pr-16" aria-live="polite">
        <div className="min-w-0 flex-1">
          <p className="font-display text-2xl leading-tight">{stop.title} <span className="font-mono text-xs text-background/60">{step + 1} of {STOPS.length}</span></p>
          <p className="mt-1 text-sm text-background/75">{error || stop.text}</p>
        </div>
        <Button className="h-11 shrink-0 rounded-full bg-background px-6 text-foreground hover:bg-background/90" disabled={busy || waiting} onClick={next}>
          {waiting ? stop.wait : last ? "Finish" : step === 0 ? "Ask the agents" : "Next"}
          {!waiting && !last && <ArrowRight aria-hidden="true" />}
        </Button>
      </div>
      <button type="button" aria-label="Close the tour" className="absolute right-3 top-3 grid size-9 place-items-center hover:bg-background/10" onClick={() => go(null)}><X className="size-4" aria-hidden="true" /></button>
    </aside>
  );
}
