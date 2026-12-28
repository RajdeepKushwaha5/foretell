"use client";

import { useState } from "react";
import { useLive } from "@/lib/api";
import type { Classroom, Reference, Topic } from "@/lib/types";
import { cn } from "@/lib/utils";
import { Empty, Eyebrow, Heading, Problem } from "./parts";

const CLASSES = ["7B", "class-2", "class-3", "class-4", "class-5", "class-6"];

export function ClassroomView({ reference }: { reference: Reference }) {
  const [classRef, setClass] = useState("7B");
  const [picked, setPicked] = useState<string | null>(null);
  const { data, error } = useLive<Classroom>(`/class/${classRef}?topic=add_unlike`);
  const student = data?.students.find((s) => s.code === picked);
  const groups = data ? groupByAnswer(data) : [];

  return (
    <div>
      <Heading eyebrow="What the teacher already has" title="A red cross doesn’t say why.">
        Every student and every answer here is made up. The agents see the same past answers you do, with codes instead of names.
      </Heading>
      <div className="mb-10 flex flex-wrap gap-2" role="group" aria-label="Class">
        {CLASSES.map((c) => (
          <button key={c} type="button" aria-pressed={c === classRef} onClick={() => { setClass(c); setPicked(null); }}
            className={cn("border px-3 py-1.5 text-sm transition-colors", c === classRef
              ? "border-foreground bg-foreground text-background" : "border-foreground/15 hover:border-foreground/50")}>
            Class {c.replace("class-", "")}
          </button>
        ))}
      </div>
      <Problem>{error?.message}</Problem>
      {data && (
        <div className="grid grid-cols-[minmax(0,1fr)] gap-10 lg:grid-cols-[minmax(0,1fr)_380px]">
          <section>
            <h2 className="font-display text-3xl">What they wrote for {data.first_question}</h2>
            <div className="mt-6 divide-y divide-foreground/10 border-y border-foreground/10">
              {groups.map(([answer, students]) => (
                <div key={answer} className="flex flex-col gap-4 py-5 sm:flex-row sm:items-center">
                  <span className={cn("w-32 shrink-0 font-display text-5xl", answer === data.first_right ? "text-tick" : "text-pen")}>
                    {answer}
                    <span className="block font-sans text-xs text-muted-foreground">
                      {answer === data.first_right ? "correct" : "wrong"}, {students.length} {students.length === 1 ? "student" : "students"}
                    </span>
                  </span>
                  <span className="flex flex-wrap gap-2">
                    {students.map((s) => (
                      <button key={s.code} type="button" aria-pressed={s.code === picked} onClick={() => setPicked(s.code)}
                        className={cn("border px-2.5 py-1 text-sm transition-colors", s.code === picked
                          ? "border-foreground bg-foreground text-background" : "border-foreground/15 bg-card hover:border-foreground/50")}>
                        {s.name}
                      </button>
                    ))}
                  </span>
                </div>
              ))}
            </div>
          </section>
          <aside className="lg:sticky lg:top-28 lg:self-start">
            {student ? (
              <div key={student.code} className="appear border border-foreground/15 bg-card p-6">
                <Eyebrow>The agents only see “{student.code}”</Eyebrow>
                <h2 className="mt-3 font-display text-3xl">{student.name}</h2>
                <p className="text-sm text-muted-foreground">{student.wrong.length} wrong out of {data.questions} past answers</p>
                <ul className="mt-5 space-y-3 text-sm">
                  {student.wrong.map((w) => (
                    <li key={w.id} className="border-t border-foreground/10 pt-3">
                      <span className="block font-mono">{w.question}</span>
                      <span className="text-pen">wrote {w.wrote}</span>
                      <span className="text-muted-foreground">, correct is {w.right}</span>
                    </li>
                  ))}
                </ul>
              </div>
            ) : <Empty>Choose a student to see their past answers.</Empty>}
          </aside>
        </div>
      )}
      <TopicMap topics={reference.topics} />
    </div>
  );
}

function groupByAnswer(data: Classroom) {
  const groups = new Map<string, Classroom["students"]>();
  for (const s of data.students) groups.set(s.first_answer, [...(groups.get(s.first_answer) ?? []), s]);
  return [...groups].sort(([a, x], [b, y]) => Number(a === data.first_right) - Number(b === data.first_right) || y.length - x.length);
}

/** How many topics deep each topic sits, so the map reads from left to right. */
function depth(topic: Topic, all: Map<string, Topic>): number {
  return topic.needs.length ? 1 + Math.max(...topic.needs.map((n) => depth(all.get(n)!, all))) : 0;
}

function TopicMap({ topics }: { topics: Topic[] }) {
  const all = new Map(topics.map((t) => [t.id, t]));
  const levels: Topic[][] = [];
  for (const t of topics) (levels[depth(t, all)] ??= []).push(t);
  return (
    <section className="mt-16 border-t border-foreground/10 pt-10">
      <Eyebrow>Topic map</Eyebrow>
      <h2 className="mt-3 font-display text-3xl">Which topic holds up the others</h2>
      <div className="mt-6 flex gap-4 overflow-x-auto pb-4" tabIndex={0} role="group" aria-label="Topics, from first to last">
        {levels.map((level, i) => (
          <ul key={i} className="flex min-w-48 flex-1 flex-col justify-center gap-3">
            {level.map((t) => (
              <li key={t.id} className="border border-foreground/15 bg-card p-4">
                <span className="font-medium">{t.name}</span>
                <span className="mt-1 block text-xs text-muted-foreground">
                  {t.needs.length ? `Needs ${t.needs.map((n) => all.get(n)!.name.toLowerCase()).join(", ")}` : "Needs nothing first"}
                </span>
                {t.unlocks > 0 && <span className="mt-2 block text-xs">Unlocks {t.unlocks} more</span>}
              </li>
            ))}
          </ul>
        ))}
      </div>
    </section>
  );
}
