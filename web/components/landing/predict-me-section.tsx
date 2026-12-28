"use client";

import { type FormEvent, useState } from "react";
import { Button } from "@/components/ui/button";
import { api, useAction } from "@/lib/api";
import { cn } from "@/lib/utils";
import { Reveal } from "./reveal";

export type Asked = { text: string; options: string[] };
type Rule = { id: string; name: string; example: string };
type Round = { game: string; questions: Asked[]; rules: Rule[] };
type Locked = { found: false; reason: string } | { found: true; questions: Asked[]; hash: string };
type Result = {
  locked: string; rule: string; note: string; hits: number; total: number; verdict: string;
  rows: { question: string; predicted: string; correct: string; hit: boolean }[];
};

/** Checks in the visitor's own browser that the predictions are the ones that were locked. */
export async function sameHash(text: string, hash: string): Promise<boolean | null> {
  if (!window.crypto?.subtle) return null; // only offered on secure addresses
  const bytes = new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text)));
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("") === hash;
}

export function PredictMeSection() {
  const [round, setRound] = useState<Round | null>(null);
  const [locked, setLocked] = useState<Locked | null>(null);
  const [mine, setMine] = useState<string[]>([]);
  const [result, setResult] = useState<Result | null>(null);
  const [checked, setChecked] = useState<boolean | null>(null);
  const { busy, error, run } = useAction();

  const start = () => run(async () => {
    const fresh = await api<Round>("/predict-me", {});
    setLocked(null); setResult(null); setMine([]); setRound(fresh);
  });
  const lock = (answers: string[]) => run(async () => setLocked(await api<Locked>(`/predict-me/${round?.game}/lock`, { answers })));
  const reveal = (answers: string[]) => run(async () => {
    const seen = await api<Result>(`/predict-me/${round?.game}/reveal`, { answers });
    setChecked(locked?.found ? await sameHash(seen.locked, locked.hash) : false);
    setMine(answers); setResult(seen);
  });

  return (
    <section id="predict-me" className="scroll-mt-20 bg-foreground py-24 text-background lg:py-32">
      <div className="mx-auto grid max-w-[1400px] grid-cols-[minmax(0,1fr)] gap-12 px-6 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] lg:gap-20 lg:px-12">
        <Reveal>
          <h2 className="font-display text-5xl leading-[0.95] tracking-tight lg:text-7xl">Can it predict <em>you?</em></h2>
          <p className="mt-8 max-w-lg text-lg leading-relaxed text-background/75">
            Play a student with one wrong rule. Answer five questions. Foretell works out your rule, locks what you will write next, and only then shows you the new questions.
          </p>
          <ol className="mt-10 space-y-4 text-lg" aria-label="How it goes">
            {["You answer like a confused student", "Foretell locks its predictions", "You answer five new questions", "Both are compared"].map((step, i) => (
              <li key={step} className={cn("flex gap-4 transition-opacity", i === at(round, locked, result) ? "opacity-100" : "opacity-55")} aria-current={i === at(round, locked, result) ? "step" : undefined}>
                <span className="w-6 font-mono text-base leading-7">{i + 1}</span>{step}
              </li>
            ))}
          </ol>
          <p className="mt-10 max-w-md text-sm text-background/60">This round uses fixed rules, not AI: four of the twelve mistakes the Exam Desk knows, with the same scoring. Nothing you type is saved.</p>
        </Reveal>

        <div className="min-h-[34rem] bg-card p-6 text-foreground lg:p-10" aria-live="polite">
          {!round && (
            <div className="flex h-full min-h-[28rem] flex-col items-start justify-center">
              <p className="font-display text-4xl leading-tight lg:text-5xl">Think of a wrong way to add fractions.</p>
              <p className="mt-4 text-muted-foreground">Can’t think of one? You can borrow one on the next step.</p>
              <Button size="lg" className="mt-8 h-14 rounded-full px-8 text-base" disabled={busy} onClick={start}>Start</Button>
            </div>
          )}
          {round && !locked && <Sheet key={round.game} title="Answer like your student" questions={round.questions} rules={round.rules} action="Lock its predictions" busy={busy} send={lock} />}
          {locked?.found === false && (
            <div className="appear flex min-h-[28rem] flex-col items-start justify-center">
              <p className="font-display text-5xl">Unknown.</p>
              <p className="mt-4 max-w-md text-lg text-muted-foreground">{locked.reason}</p>
              <Button size="lg" className="mt-8 rounded-full px-8" disabled={busy} onClick={start}>Play again</Button>
            </div>
          )}
          {locked?.found && !result && (
            <div className="appear">
              <div className="mb-8 border border-foreground p-4">
                <p className="font-medium">Five predictions are locked.</p>
                <p className="mt-1 break-all font-mono text-xs text-muted-foreground"><span className="sr-only">Fingerprint: </span>{locked.hash}</p>
              </div>
              <Sheet title="Now answer these the same way" questions={locked.questions} action="Compare" busy={busy} send={reveal} />
            </div>
          )}
          {result && <Outcome result={result} mine={mine} checked={checked} busy={busy} again={start} />}
          {error && <p role="alert" className="mt-4 text-sm text-pen">{error}</p>}
        </div>
      </div>
    </section>
  );
}

function at(round: Round | null, locked: Locked | null, result: Result | null) {
  if (result) return 3;
  return locked?.found ? 2 : round && locked ? 1 : 0;
}

export function Sheet({ title, questions, rules, action, busy, send }: {
  title: string; questions: Asked[]; rules?: Rule[]; action: string; busy: boolean; send: (answers: string[]) => void;
}) {
  const [answers, setAnswers] = useState<string[]>(questions.map(() => ""));
  const [borrowed, setBorrowed] = useState("");
  const write = (i: number, text: string) => setAnswers((old) => old.map((a, n) => (n === i ? text : a)));
  const submit = (e: FormEvent) => { e.preventDefault(); send(answers.map((a) => a.trim())); };
  return (
    <form onSubmit={submit} className="appear">
      <h3 className="font-display text-4xl">{title}</h3>
      {rules && (
        <details className="mt-4 text-sm">
          <summary className="cursor-pointer underline underline-offset-4">Borrow a wrong rule. Foretell isn’t told which one</summary>
          <div className="mt-3 grid gap-2 sm:grid-cols-2">
            {rules.map((r) => (
              <button key={r.id} type="button" aria-pressed={borrowed === r.id} onClick={() => setBorrowed(r.id)}
                className={cn("border p-3 text-left transition-colors", borrowed === r.id ? "border-foreground bg-foreground text-background" : "border-foreground/20 hover:border-foreground")}>
                <span className="block">{r.name}</span><span className="mt-1 block font-mono text-xs opacity-75">{r.example}</span>
              </button>
            ))}
          </div>
        </details>
      )}
      <ul className="mt-6 divide-y divide-foreground/10 border-y border-foreground/10">
        {questions.map((q, i) => (
          <li key={q.text} className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2 py-3">
            <span className="text-lg" id={`q-${action[0]}-${i}`}>{q.text}</span>
            {q.options.length > 0 ? (
              <span role="group" aria-labelledby={`q-${action[0]}-${i}`} className="flex gap-2">
                {q.options.map((o) => (
                  <button key={o} type="button" aria-pressed={answers[i] === o} onClick={() => write(i, o)}
                    className={cn("h-11 w-16 border font-mono transition-colors", answers[i] === o ? "border-foreground bg-foreground text-background" : "border-foreground/25 hover:border-foreground")}>{o}</button>
                ))}
              </span>
            ) : (
              <input aria-labelledby={`q-${action[0]}-${i}`} value={answers[i]} onChange={(e) => write(i, e.target.value)} maxLength={12} placeholder="2/5" autoComplete="off"
                className="h-11 w-[8.5rem] border border-foreground/25 bg-background px-3 font-mono text-lg placeholder:text-foreground/25" />
            )}
          </li>
        ))}
      </ul>
      <Button type="submit" size="lg" className="mt-6 h-12 rounded-full px-8" disabled={busy || answers.some((a) => !a.trim())}>{action}</Button>
    </form>
  );
}

function Outcome({ result, mine, checked, busy, again }: { result: Result; mine: string[]; checked: boolean | null; busy: boolean; again: () => void }) {
  const right = result.verdict === "PASSED";
  return (
    <div className="appear">
      <p className="font-display text-6xl leading-none lg:text-7xl"><span className={right ? "text-tick" : "text-pen"}>{result.hits}</span> of {result.total}</p>
      <p className="mt-3 text-lg">{right ? <>It knew what you would write. Your rule: <strong className="font-medium">{result.rule.toLowerCase()}</strong>.</> : <>You didn’t write what it predicted, so its claim (“{result.rule.toLowerCase()}”) fails. An agent would lose trust here.</>}</p>
      <div className="mt-6 overflow-x-auto">
        <table className="w-full min-w-[420px] text-left">
          <thead><tr className="border-y border-foreground/10 text-xs text-muted-foreground">{["Question", "It predicted", "You wrote", "Correct"].map((h) => <th key={h} className="py-2 pr-4 font-normal">{h}</th>)}</tr></thead>
          <tbody>
            {result.rows.map((r, i) => (
              <tr key={r.question} className="border-b border-foreground/10">
                <td className="py-3 pr-4">{r.question}</td>
                <td className={cn("py-3 pr-4 font-mono", r.hit ? "text-tick" : "text-pen line-through")}>{r.predicted}</td>
                <td className="py-3 pr-4 font-mono font-medium">{mine[i]}</td>
                <td className="py-3 font-mono text-muted-foreground">{r.correct}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {checked !== null && <p className={cn("mt-4 text-sm", checked ? "text-tick" : "text-pen")}>{checked ? "Checked in your browser: these are the predictions that were locked before you answered." : "These don’t match what was locked."}</p>}
      {right && <p className="mt-2 text-sm text-muted-foreground">What would help this student: {result.note}</p>}
      <div className="mt-6 flex flex-wrap gap-3">
        <Button size="lg" className="rounded-full px-8" disabled={busy} onClick={again}>Play again</Button>
        <Button asChild size="lg" variant="outline" className="rounded-full border-foreground/20 px-8"><a href="/console/#tour">See agents do this for a class</a></Button>
      </div>
    </div>
  );
}
