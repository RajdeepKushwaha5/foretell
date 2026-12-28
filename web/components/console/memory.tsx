"use client";

import { useState } from "react";
import { Search } from "lucide-react";
import { Button } from "@/components/ui/button";
import { api, useAction, useLive } from "@/lib/api";
import type { Entry, Reference } from "@/lib/types";
import { cn } from "@/lib/utils";
import { Empty, Eyebrow, Heading, Problem, Status } from "./parts";

type Answer = { known: boolean; answer: string; sources: number[] };

export function MemoryView({ reference }: { reference: Reference }) {
  const [topic, setTopic] = useState("");
  const [words, setWords] = useState("");
  const [picked, setPicked] = useState<number | null>(null);
  const query = new URLSearchParams({ topic, words });
  const { data, error, reload } = useLive<Entry[]>(`/memory?${query}`, 4000);
  const { busy, error: failed, run } = useAction();
  const field = "h-11 border border-foreground/20 bg-card px-3 text-sm";

  return (
    <div>
      <Heading eyebrow="Shared classroom memory" title="Only what came true gets used.">
        Agents and teachers search the same memory. Claims that failed stay visible, but nothing is ever built on them.
      </Heading>
      <Ask show={setPicked} />
      <div className="mb-6 mt-12 flex flex-wrap items-center gap-2">
        <label className="sr-only" htmlFor="topic">Topic</label>
        <select id="topic" className={cn(field, "w-full sm:w-auto")} value={topic} onChange={(e) => setTopic(e.target.value)}>
          <option value="">All topics</option>
          {reference.topics.map((t) => <option key={t.id} value={t.id}>{t.name}, and what it needs</option>)}
        </select>
        <label className="sr-only" htmlFor="words">Search words</label>
        <input id="words" className={cn(field, "min-w-40 flex-1")} placeholder="Search words" maxLength={100} value={words} onChange={(e) => setWords(e.target.value)} />
        <Button variant="outline" className="h-11 rounded-full px-5" disabled={busy}
          onClick={() => run(async () => { await api("/move-time", { days: 15 }); reload(); })}>
          Move the clock 15 days
        </Button>
      </div>
      <Problem>{error?.message ?? failed}</Problem>
      <div className="grid grid-cols-[minmax(0,1fr)] gap-10 lg:grid-cols-[minmax(0,1fr)_400px]">
        <div>
          {data?.length === 0 && <Empty>Nothing here yet. Finish a job and its results land here.</Empty>}
          <ul className="divide-y divide-foreground/10 border-y border-foreground/10">
            {data?.map((e) => (
              <li key={e.id}>
                <button type="button" onClick={() => setPicked(e.id)} aria-pressed={picked === e.id}
                  className={cn("flex w-full flex-col gap-2 px-3 py-4 text-left transition-colors hover:bg-secondary sm:flex-row sm:items-start sm:justify-between", picked === e.id && "bg-secondary")}>
                  <span>
                    <span className="font-mono text-xs text-muted-foreground">#{e.id} {e.kind}, class {e.class_ref.replace("class-", "")}, {e.topic_name}, by {e.author}</span>
                    <span className="mt-1 block leading-snug">{title(e, reference)}</span>
                  </span>
                  <Status value={e.status} />
                </button>
              </li>
            ))}
          </ul>
        </div>
        <aside className="lg:sticky lg:top-28 lg:self-start">
          {picked ? <Trace key={picked} id={picked} reference={reference} changed={reload} /> : <Empty>Choose an entry to follow it back to the students’ answers.</Empty>}
        </aside>
      </div>
    </div>
  );
}

function title(e: Entry, reference: Reference) {
  if (e.kind === "claim") return reference.mistakes[e.body.mistake!]?.name ?? "Unknown cause";
  return (e.kind === "plan" ? e.body.summary : e.body.note) ?? "";
}

function Ask({ show }: { show: (id: number) => void }) {
  const [question, setQuestion] = useState("Why can’t 7B add fractions?");
  const [answer, setAnswer] = useState<Answer | null>(null);
  const { busy, error, run } = useAction();
  return (
    <form className="bg-foreground p-6 text-background lg:p-8"
      onSubmit={(e) => { e.preventDefault(); run(async () => setAnswer(await api<Answer>(`/ask?${new URLSearchParams({ question })}`))); }}>
      <label htmlFor="question" className="font-mono text-xs text-background/70">Ask the memory. It only answers from claims that passed.</label>
      <div className="mt-3 flex items-end gap-3 border-b border-background/30">
        <input id="question" value={question} minLength={2} maxLength={200} required onChange={(e) => setQuestion(e.target.value)}
          className="min-w-0 flex-1 bg-transparent pb-2 font-display text-2xl focus:outline-none focus-visible:ring-1 focus-visible:ring-background lg:text-3xl" />
        <Button type="submit" size="icon" variant="ghost" disabled={busy} aria-label="Ask" className="hover:bg-background/10 hover:text-background"><Search /></Button>
      </div>
      <div aria-live="polite">
        {answer && (
          <p className="appear mt-5 max-w-4xl text-lg leading-relaxed">
            {answer.answer}{" "}
            {answer.sources.map((id) => (
              <button key={id} type="button" onClick={() => show(id)} className="mr-2 font-mono text-sm underline underline-offset-4">source #{id}</button>
            ))}
          </p>
        )}
      </div>
      <Problem>{error}</Problem>
    </form>
  );
}

function Trace({ id, reference, changed }: { id: number; reference: Reference; changed: () => void }) {
  const { data, error, reload } = useLive<{ chain: Entry[] }>(`/memory/${id}/trace`);
  const { busy, error: failed, run } = useAction();
  const first = data?.chain[0];
  return (
    <div className="border border-foreground/15 bg-card p-6">
      <Eyebrow>Where #{id} comes from</Eyebrow>
      <Problem>{error?.message}</Problem>
      <ol className="mt-5 space-y-5">
        {data?.chain.map((e) => (
          <li key={e.id} className="appear border-l-2 border-foreground/20 pl-4 text-sm">
            <span className="font-mono text-xs text-muted-foreground">#{e.id} {e.kind} by {e.author}</span>
            <p className="my-1 leading-snug">{title(e, reference)}</p>
            <Status value={e.status} />
            {e.body.total ? <p className="mt-2">{e.body.hits} of {e.body.total} predictions came true.</p> : null}
            {e.sources.some((s) => s.startsWith("ans_")) && (
              <details className="mt-2">
                <summary className="cursor-pointer text-xs underline underline-offset-4">{e.sources.length} student answers it started from</summary>
                <p className="mt-1 break-words font-mono text-xs text-muted-foreground">{e.sources.join(" ")}</p>
              </details>
            )}
          </li>
        ))}
      </ol>
      {first?.kind === "claim" && ["PASSED", "OLD"].includes(first.status) && (
        <div className="mt-6 border-t border-foreground/10 pt-5">
          <Button variant="outline" className="rounded-full border-pen text-pen hover:bg-pen-soft hover:text-pen" disabled={busy}
            onClick={() => run(async () => { await api(`/memory/${id}/recall`, { reason: "Taken back by the teacher" }); reload(); changed(); })}>
            Take this back
          </Button>
          <p className="mt-2 text-xs text-muted-foreground">Everything built on it gets flagged too.</p>
        </div>
      )}
      <Problem>{failed}</Problem>
    </div>
  );
}
