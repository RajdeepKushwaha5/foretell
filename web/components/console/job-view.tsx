"use client";

import { useState } from "react";
import { ArrowRight, Check, ChevronDown, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { api, useAction, useLive } from "@/lib/api";
import type { Claim, Entry, Job, JobLine, Record_, Reference } from "@/lib/types";
import { cn } from "@/lib/utils";
import { NetworkMap } from "./network-map";
import { clock, Empty, Eyebrow, Heading, Problem, Status } from "./parts";

const STEPS = [
  { states: ["FINDING_CAUSE"], name: "Claim", who: "Finder" },
  { states: ["NEEDS_CHALLENGER", "CHALLENGING"], name: "Challenge", who: "Challenger" },
  { states: ["PREDICTING"], name: "Predict", who: "Finder and Challenger" },
  { states: ["NEEDS_COACH", "WRITING_LESSON"], name: "Lesson", who: "Coach" },
  { states: ["WAITING_FOR_TEACHER"], name: "Approve", who: "Teacher" },
];
const OVER = ["DONE", "CLOSED", "STOPPED"];
const CLASSES = ["7B", "class-2", "class-3", "class-4", "class-5", "class-6"];

export function JobView({ reference, jobId, choose }: {
  reference: Reference; jobId: number | null; choose: (id: number) => void;
}) {
  const { data: job, error, reload } = useLive<Job>(jobId ? `/jobs/${jobId}` : null, 900);
  const { data: list } = useLive<JobLine[]>("/jobs", 5000);

  return (
    <div>
      <div className="mb-2 flex flex-col gap-6 lg:mb-0 lg:flex-row lg:items-end lg:justify-between">
        <Heading eyebrow={job ? `Job ${job.id}, class ${job.class_ref.replace("class-", "")}` : "Live job"}
          title={job ? `Why are ${job.students.length} students failing ${job.topic_name.toLowerCase()}?` : "Ask the agents why a class is stuck"} />
        <NewJob reference={reference} opened={choose} />
      </div>
      <Problem>{error?.message}</Problem>
      {!jobId && <Empty>No job yet. Press “Ask the agents” and watch three agents find each other and work it out.</Empty>}
      {job && (
        <>
          <Steps job={job} />
          <NetworkMap job={job} />
          {job.state === "WAITING_FOR_TEACHER" || job.state === "DONE" ? <Plan job={job} reload={reload} /> : null}
          {job.state === "CLOSED" && <p className="mb-8 border border-foreground/15 bg-card p-5 text-lg">{job.note}. The agents would rather say so than guess.</p>}
          <div className="grid grid-cols-[minmax(0,1fr)] gap-10 lg:grid-cols-[minmax(0,1fr)_340px]">
            <div className="space-y-8">
              {job.claims.filter((c) => c.status !== "DROPPED").map((c) => <ClaimCard key={c.id} claim={c} reference={reference} />)}
              {job.claims.length === 0 && !OVER.includes(job.state) && <Empty>{job.finder ?? "A Finder"} is reading the past answers.</Empty>}
            </div>
            <Feed job={job} reload={reload} />
          </div>
        </>
      )}
      {list && list.length > 1 && (
        <div className="mt-14 border-t border-foreground/10 pt-6">
          <Eyebrow>Earlier jobs</Eyebrow>
          <div className="mt-4 flex flex-wrap gap-2">
            {list.map((j) => (
              <button key={j.id} type="button" onClick={() => choose(j.id)} aria-current={j.id === jobId}
                className={cn("border px-3 py-1.5 text-sm transition-colors", j.id === jobId
                  ? "border-foreground bg-foreground text-background" : "border-foreground/15 hover:border-foreground/50")}>
                {j.id}: class {j.class_ref.replace("class-", "")}, {j.topic_name.toLowerCase()}
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

/** AI replies sometimes come without a capital letter or a full stop. */
function sentence(text: string) {
  const clean = text.trim();
  return clean && `${clean[0].toUpperCase()}${clean.slice(1)}${/[.!?]$/.test(clean) ? "" : "."}`;
}

function NewJob({ reference, opened }: { reference: Reference; opened: (id: number) => void }) {
  const [classRef, setClass] = useState("7B");
  const [topic, setTopic] = useState("add_unlike");
  const { busy, error, run } = useAction();
  const field = "h-11 max-w-full border border-foreground/20 bg-card px-3 text-sm";
  return (
    <div>
      <div className="flex flex-wrap items-center gap-2 lg:flex-nowrap">
        <label className="sr-only" htmlFor="class">Class</label>
        <select id="class" className={field} value={classRef} onChange={(e) => setClass(e.target.value)}>
          {CLASSES.map((c) => <option key={c} value={c}>Class {c.replace("class-", "")}</option>)}
        </select>
        <label className="sr-only" htmlFor="topic">Topic</label>
        <select id="topic" className={field} value={topic} onChange={(e) => setTopic(e.target.value)}>
          {reference.topics.filter((t) => t.askable).map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
        </select>
        <Button className="group h-11 rounded-full px-6" disabled={busy}
          onClick={() => run(async () => opened((await api<{ id: number }>("/jobs", { class_ref: classRef, topic })).id))}>
          Ask the agents
          <ArrowRight className="transition-transform group-hover:translate-x-1" aria-hidden="true" />
        </Button>
      </div>
      <Problem>{error}</Problem>
    </div>
  );
}

function Steps({ job }: { job: Job }) {
  const now = job.state === "DONE" ? STEPS.length : STEPS.findIndex((s) => s.states.includes(job.state));
  return (
    <ol className="mb-6 mt-6 grid grid-cols-2 gap-px border border-foreground/10 bg-foreground/10 md:grid-cols-5">
      {STEPS.map((step, i) => (
        <li key={step.name} aria-current={i === now ? "step" : undefined}
          className={cn("px-4 py-3 transition-colors duration-500 last:col-span-2 md:last:col-span-1", i === now ? "bg-foreground text-background" : "bg-background")}>
          <span className="flex items-center gap-2 font-display text-xl">
            {step.name}
            {i < now && <Check className="size-4 text-tick" aria-label="done" />}
            {i === now && <span className="size-2 animate-pulse rounded-full bg-background" aria-hidden="true" />}
          </span>
          <span className={cn("text-xs", i === now ? "text-background/70" : "text-muted-foreground")}>{step.who}</span>
        </li>
      ))}
    </ol>
  );
}

function ClaimCard({ claim, reference }: { claim: Claim; reference: Reference }) {
  const { body, challenge, tests } = claim;
  const revealed = tests.filter((t) => t.real !== null);
  const [open, setOpen] = useState(true);
  return (
    <article className={cn("appear border bg-card", claim.status === "WRONG" ? "border-pen/40" : claim.status === "PASSED" ? "border-tick/40" : "border-foreground/15")}>
      <header className="p-6 lg:p-8">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <Eyebrow>{claim.author} claims, {body.made_with}</Eyebrow>
          <span key={claim.status} className="stamp"><Status value={claim.status} /></span>
        </div>
        <h2 className="mt-4 text-balance font-display text-3xl leading-tight">{reference.mistakes[body.mistake!]?.name}</h2>
        <p className="mt-2 text-muted-foreground">
          The same cause for {body.group!.length} students: <span className="font-mono text-sm">{body.group!.join(" ")}</span>
        </p>
        {body.reason && <p className="mt-3 max-w-2xl leading-relaxed">“{body.reason}”</p>}
        {challenge && (
          <p className="mt-4 border-l-2 border-foreground/20 pl-4 text-sm leading-relaxed">
            <strong>The Challenger:</strong>{" "}
            {challenge.rival_name ? <>it could also be this: <em>{challenge.rival_name.toLowerCase()}</em>.</> : "no other serious explanation."}{" "}
            <span className="text-muted-foreground">{sentence(challenge.reason)}</span>
            <span className={cn("mt-1 block", challenge.ok ? "text-tick" : "text-pen")}>Checked by code: {challenge.check}.</span>
          </p>
        )}
      </header>
      {body.total ? <Score body={body} author={claim.author} /> : tests.length > 0 && (
        <p className="border-t border-foreground/10 px-6 py-5 lg:px-8">
          {tests.length} new questions are ready and {claim.predictions_locked} predictions are locked. The answers don’t exist yet.
        </p>
      )}
      {revealed.length > 0 && (
        <div className="border-t border-foreground/10">
          <button type="button" onClick={() => setOpen(!open)} aria-expanded={open}
            className="flex w-full items-center justify-between px-6 py-3 text-sm hover:bg-secondary lg:px-8">
            Every prediction, next to what the student wrote
            <ChevronDown className={cn("size-4 transition-transform", open && "rotate-180")} aria-hidden="true" />
          </button>
          {open && <Predictions claim={claim} />}
        </div>
      )}
    </article>
  );
}

function Score({ body, author }: { body: Claim["body"]; author: string }) {
  const rows = [
    { who: author, hits: body.hits!, total: body.total! },
    ...(body.rival_total ? [{ who: "The rival", hits: body.rival_hits!, total: body.rival_total }] : []),
  ];
  return (
    <div className="grid grid-cols-2 gap-px border-t border-foreground/10 bg-foreground/10">
      {rows.map((r) => (
        <div key={r.who} className={cn("bg-card px-6 py-5 lg:px-8", rows.length === 1 && "col-span-2")}>
          <span className={cn("font-display text-5xl tabular-nums", r.hits >= 0.8 * r.total ? "text-tick" : "text-pen")}>
            {r.hits}<span className="text-2xl text-muted-foreground"> of {r.total}</span>
          </span>
          <span className="mt-1 block text-sm text-muted-foreground">{r.who} predicted exactly right</span>
        </div>
      ))}
    </div>
  );
}

function Predictions({ claim }: { claim: Claim }) {
  const rival = claim.tests.some((t) => t.rival_expected !== null);
  return (
    <div className="relative overflow-x-auto">
      <table className="w-full min-w-[520px] text-sm">
        <thead>
          <tr className="border-y border-foreground/10 text-left text-xs text-muted-foreground">
            <th className="px-6 py-2 font-normal lg:pl-8">Student</th>
            <th className="px-3 py-2 font-normal">New question</th>
            <th className="px-3 py-2 font-normal">{claim.author}</th>
            {rival && <th className="px-3 py-2 font-normal">Rival</th>}
            <th className="px-3 py-2 font-normal">Student wrote</th>
            <th className="px-3 py-2 pr-6 font-normal"><span className="sr-only">Result</span></th>
          </tr>
        </thead>
        <tbody className="font-mono">
          {claim.tests.map((t, i) => (
            <tr key={`${t.round}-${i}`} className="appear border-b border-foreground/5 last:border-0" style={{ animationDelay: `${i * 70}ms` }}>
              <td className="px-6 py-2 text-muted-foreground lg:pl-8">{t.student}</td>
              <td className="px-3 py-2">{t.question}</td>
              <td className={cn("px-3 py-2", t.hit === false && "text-pen line-through")}>{t.expected}</td>
              {rival && <td className="px-3 py-2 text-muted-foreground">{t.rival_expected}</td>}
              <td className="px-3 py-2 font-semibold">{t.real}</td>
              <td className="px-3 py-2 pr-6">
                {t.hit ? <Check className="size-4 text-tick" aria-label="match" /> : <X className="size-4 text-pen" aria-label="miss" />}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Plan({ job, reload }: { job: Job; reload: () => void }) {
  const { busy, error, run } = useAction();
  const [reason, setReason] = useState("");
  const [rejecting, setRejecting] = useState(false);
  const plan = job.plan;
  if (!plan) return null;
  const act = (what: string, body = {}) => run(async () => { await api(`/jobs/${job.id}/${what}`, body); setRejecting(false); reload(); });
  return (
    <section id="plan" className="appear mb-10 scroll-mt-40 bg-foreground p-6 text-background lg:p-10">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <Eyebrow className="text-background/60">What to teach on Monday</Eyebrow>
        <Status value={plan.status} />
      </div>
      <h2 className="mt-5 max-w-4xl text-balance font-display text-3xl leading-tight lg:text-4xl">{plan.body.summary}</h2>
      <div className="mt-8 grid grid-cols-1 gap-6 lg:grid-cols-2">
        {job.lessons.filter((l) => l.status !== "REJECTED").map((l) => <Lesson key={l.id} lesson={l} />)}
      </div>
      {plan.status === "WAITING" && (
        <div className="mt-8 border-t border-background/15 pt-6">
          <p className="mb-4 max-w-2xl text-sm text-background/70">
            Code checked every answer key. Read the notes, then decide. Nothing reaches the class without you.
          </p>
          {rejecting ? (
            <form className="flex flex-wrap gap-2" onSubmit={(e) => { e.preventDefault(); act("reject", { reason }); }}>
              <label className="sr-only" htmlFor="reason">What should change?</label>
              <input id="reason" autoFocus value={reason} maxLength={300} onChange={(e) => setReason(e.target.value)} placeholder="What should change?"
                className="h-11 min-w-0 flex-1 border border-background/30 bg-transparent px-3 placeholder:text-background/50" />
              <Button type="submit" variant="secondary" className="h-11 rounded-full px-6" disabled={busy}>Send back</Button>
              <Button type="button" variant="ghost" className="h-11 rounded-full px-6 hover:bg-background/10 hover:text-background" onClick={() => setRejecting(false)}>Cancel</Button>
            </form>
          ) : (
            <div className="flex flex-wrap gap-3">
              <Button className="h-11 rounded-full bg-background px-8 text-foreground hover:bg-background/90" disabled={busy} onClick={() => act("approve")}>Approve</Button>
              <Button variant="outline" className="h-11 rounded-full border-background/30 bg-transparent px-8 hover:bg-background/10 hover:text-background" onClick={() => setRejecting(true)}>Reject</Button>
            </div>
          )}
          <Problem>{error}</Problem>
        </div>
      )}
    </section>
  );
}

function Lesson({ lesson }: { lesson: Entry }) {
  return (
    <div className="border border-background/15 p-5">
      <h3 className="font-display text-2xl">{lesson.topic_name}</h3>
      <p className="mt-1 text-xs text-background/60">{lesson.author}, for {lesson.body.students!.join(" ")}, {lesson.body.made_with}</p>
      <p className="mt-3 leading-relaxed text-background/90">{lesson.body.note}</p>
      <ul className="mt-4 grid grid-cols-1 gap-x-6 gap-y-1 font-mono text-sm text-background/80 sm:grid-cols-2">
        {lesson.body.practice!.map((p) => <li key={p.question}>{p.question} <span className="text-background/60">{p.question.includes("?") ? "→" : "="} {p.answer}</span></li>)}
      </ul>
    </div>
  );
}

function Feed({ job, reload }: { job: Job; reload: () => void }) {
  const { busy, error, run } = useAction();
  return (
    <aside className="lg:sticky lg:top-28 lg:self-start">
      <div className="border border-foreground/15">
        <div className="flex items-center justify-between border-b border-foreground/10 px-4 py-3">
          <span className="font-mono text-xs text-muted-foreground">Who did what, and why</span>
          {!OVER.includes(job.state) && (
            <button type="button" disabled={busy} className="text-xs text-pen underline underline-offset-4"
              onClick={() => run(async () => { await api(`/jobs/${job.id}/stop`, {}); reload(); })}>Stop this job</button>
          )}
        </div>
        <ol className="max-h-[70vh] overflow-y-auto" aria-live="polite" tabIndex={0} aria-label="Everything that happened in this job, newest first">
          {[...job.history].reverse().map((r) => <FeedLine key={r.number} record={r} />)}
        </ol>
      </div>
      <Problem>{error}</Problem>
    </aside>
  );
}

function FeedLine({ record }: { record: Record_ }) {
  const candidates = record.body.candidates;
  return (
    <li className="appear border-b border-foreground/5 px-4 py-3 text-sm last:border-0">
      <span className="flex justify-between gap-2 text-xs text-muted-foreground">
        <span className="font-medium text-foreground">{record.actor}</span>
        <time className="font-mono">{clock(record.at)}</time>
      </span>
      <span className={cn("mt-1 block leading-snug", record.action === "refused" && "text-pen")}>{record.reason}</span>
      {candidates && (
        <details className="mt-2">
          <summary className="cursor-pointer text-xs underline underline-offset-4">Why this one? {candidates.length} looked at</summary>
          <ul className="mt-2 space-y-2">
            {candidates.map((c) => (
              <li key={c.agent_id} className={cn("border-l-2 pl-3 text-xs", c.chosen ? "border-tick" : "border-foreground/15 text-muted-foreground")}>
                <strong className="font-medium text-foreground">{c.name}</strong> of {c.owner_name}: {c.reason}
              </li>
            ))}
          </ul>
        </details>
      )}
    </li>
  );
}
