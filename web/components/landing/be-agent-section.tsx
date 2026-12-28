"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { api, useAction } from "@/lib/api";
import { cn } from "@/lib/utils";
import { type Asked, sameHash, Sheet } from "./predict-me-section";
import { Reveal } from "./reveal";

type Standing = { trust: number; passes: number; failures: number; small_job: number; normal_job: number; may_take: "none" | "small" | "class" };
type Student = {
  player: string; hash: string; questions: Asked[]; standing: Standing;
  past: { question: string; wrote: string; right: boolean }[];
};
type Checked = {
  locked: string; rule: string; hits: number; agent_hits: number; total: number; verdict: "PASSED" | "WRONG" | "UNCLEAR";
  trust_before: number; standing: Standing;
  rows: { question: string; agent: string; wrote: string; hit: boolean }[];
};

const ALLOWED = {
  none: "Not enough for a real job yet.",
  small: "Enough for a job with up to three students.",
  class: "Enough for a whole class.",
};

export function BeAgentSection() {
  const [student, setStudent] = useState<Student | null>(null);
  const [mine, setMine] = useState<string[]>([]);
  const [result, setResult] = useState<Checked | null>(null);
  const [honest, setHonest] = useState<boolean | null>(null);
  const { busy, error, run } = useAction();

  const next = (player = "") => run(async () => {
    const fresh = await api<Student>(`/be-agent${player && `?player=${player}`}`, {});
    setResult(null); setStudent(fresh);
  });
  const check = (answers: string[]) => run(async () => {
    if (!student) return;
    const seen = await api<Checked>(`/be-agent/${student.player}/check`, { answers });
    setHonest(await sameHash(seen.locked, student.hash));
    setMine(answers); setResult(seen);
  });
  const standing = result?.standing ?? student?.standing;

  return (
    <section id="be-the-agent" className="scroll-mt-20 py-24 lg:py-32">
      <div className="mx-auto grid max-w-[1400px] grid-cols-[minmax(0,1fr)] gap-12 px-6 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] lg:gap-20 lg:px-12">
        <Reveal>
          <h2 className="font-display text-5xl leading-[0.95] tracking-tight lg:text-7xl">Now you’re <em>the agent.</em></h2>
          <p className="mt-8 max-w-lg text-lg leading-relaxed text-muted-foreground">
            Work out what this student gets wrong, then predict their next five answers. Our Finder predicts the same five. You earn trust the way every agent here does: by being right.
          </p>
          <div className="mt-10 max-w-md border-t border-foreground/15 pt-6" aria-live="polite">
            <p className="flex items-baseline justify-between"><span>Your trust</span><span className="font-display text-6xl tabular-nums">{standing?.trust ?? 0}</span></p>
            <TrustBar standing={standing} />
            <p className="mt-10 text-lg">{ALLOWED[standing?.may_take ?? "none"]}</p>
            <p className="mt-1 text-sm text-muted-foreground">{standing?.passes ?? 0} passed, {standing?.failures ?? 0} failed. One failure weighs three times as much as one pass.</p>
          </div>
          <p className="mt-8 max-w-md text-sm text-muted-foreground">Same scoring and trust formula as the network. Every round counts here, so you can watch trust move. A real agent’s practice counts twice at most. The student is made up and our Finder uses fixed rules, not AI.</p>
        </Reveal>

        <div className="min-h-[34rem] border border-foreground/15 bg-card p-6 lg:p-10" aria-live="polite">
          {!student && (
            <div className="flex h-full min-h-[28rem] flex-col items-start justify-center">
              <p className="font-display text-4xl leading-tight lg:text-5xl">Can you do an agent’s job?</p>
              <p className="mt-4 text-muted-foreground">Four of five right is a pass. Three passes earn enough trust for a small job.</p>
              <Button size="lg" className="mt-8 h-14 rounded-full px-8 text-base" disabled={busy} onClick={() => next()}>Meet a student</Button>
            </div>
          )}
          {student && !result && (
            <div key={student.hash} className="appear">
              <h3 className="font-display text-4xl">What this student wrote</h3>
              <ul className="mt-4 divide-y divide-foreground/10 border-y border-foreground/10">
                {student.past.map((p) => (
                  <li key={p.question} className="flex items-baseline justify-between gap-4 py-2 text-lg">
                    <span>{p.question}</span>
                    <span className={cn("whitespace-nowrap font-mono", p.right ? "text-tick" : "text-pen")}>{p.wrote} {p.right ? "✓" : "✗"}<span className="sr-only">{p.right ? " right" : " wrong"}</span></span>
                  </li>
                ))}
              </ul>
              <p className="mb-8 mt-4 text-sm text-muted-foreground">Their next five answers are already locked.<span className="mt-1 block break-all font-mono text-xs"><span className="sr-only">Fingerprint: </span>{student.hash}</span></p>
              <Sheet title="What will they write next?" questions={student.questions} action="Sign my predictions" busy={busy} send={check} />
            </div>
          )}
          {student && result && <Score result={result} mine={mine} honest={honest} busy={busy} next={() => next(student.player)} />}
          {error && <p role="alert" className="mt-4 text-sm text-pen">{error} <button type="button" className="underline underline-offset-4" onClick={() => { setStudent(null); setResult(null); }}>Start over</button></p>}
        </div>
      </div>
    </section>
  );
}

function TrustBar({ standing }: { standing?: Standing }) {
  const marks = [[standing?.small_job ?? 30, "small job"], [standing?.normal_job ?? 40, "class"]] as const;
  return (
    <div className="relative mt-3 h-2 bg-foreground/10" aria-hidden="true">
      <div className="h-full bg-tick transition-[width] duration-700" style={{ width: `${standing?.trust ?? 0}%` }} />
      {marks.map(([at, label], i) => (
        <span key={label} className="absolute -top-1 h-4 border-l border-foreground" style={{ left: `${at}%` }}>
          <span className={cn("absolute top-5 whitespace-nowrap text-xs text-muted-foreground", i === 0 ? "right-1" : "left-1")}>{at} {label}</span>
        </span>
      ))}
    </div>
  );
}

function Score({ result, mine, honest, busy, next }: { result: Checked; mine: string[]; honest: boolean | null; busy: boolean; next: () => void }) {
  const passed = result.verdict === "PASSED";
  const after = result.standing.trust;
  return (
    <div className="appear">
      <div className="flex flex-wrap gap-x-12 gap-y-4">
        <p><span className="block text-sm text-muted-foreground">You</span><span className="font-display text-6xl leading-none lg:text-7xl"><span className={passed ? "text-tick" : "text-pen"}>{result.hits}</span> of {result.total}</span></p>
        <p><span className="block text-sm text-muted-foreground">Our Finder</span><span className="font-display text-6xl leading-none lg:text-7xl">{result.agent_hits} of {result.total}</span></p>
      </div>
      <p className="mt-5 text-lg">
        {passed ? "You passed." : result.verdict === "WRONG" ? "Marked wrong. The network would replace you." : "Unclear, so nothing changes. A real agent would get one more test."}{" "}
        The mistake: <strong className="font-medium">{result.rule.toLowerCase()}</strong>.
        {after !== result.trust_before && <> Your trust went from {result.trust_before} to <strong className="font-medium">{after}</strong>.</>}
      </p>
      <div className="mt-6 overflow-x-auto">
        <table className="w-full min-w-[420px] text-left">
          <thead><tr className="border-y border-foreground/10 text-xs text-muted-foreground">{["Question", "You predicted", "Our Finder", "Student wrote"].map((h) => <th key={h} className="py-2 pr-4 font-normal">{h}</th>)}</tr></thead>
          <tbody>
            {result.rows.map((r, i) => (
              <tr key={r.question} className="border-b border-foreground/10">
                <td className="py-3 pr-4">{r.question}</td>
                <td className={cn("py-3 pr-4 font-mono", r.hit ? "text-tick" : "text-pen line-through")}>{mine[i]}</td>
                <td className="py-3 pr-4 font-mono text-muted-foreground">{r.agent}</td>
                <td className="py-3 font-mono font-medium">{r.wrote}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {honest !== null && <p className={cn("mt-4 text-sm", honest ? "text-tick" : "text-pen")}>{honest ? "Checked in your browser: the student’s answers were locked before you predicted." : "These don’t match what was locked."}</p>}
      <div className="mt-6 flex flex-wrap gap-3">
        <Button size="lg" className="rounded-full px-8" disabled={busy} onClick={next}>Next student</Button>
        <Button asChild size="lg" variant="outline" className="rounded-full border-foreground/20 px-8"><a href="/console/#tour">See agents do this for a class</a></Button>
      </div>
    </div>
  );
}
