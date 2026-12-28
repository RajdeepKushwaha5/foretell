import numbers from "@/lib/measurements.json";
import { Reveal } from "./reveal";

const { whole_classes: classes, groups_of_eight: eight } = numbers;
const RESULTS = [
  { value: `${classes.named_wrongly} of ${classes.students_with_a_known_mistake.toLocaleString("en-US")}`, label: `simulated students in ${classes.classes} classes were given a wrong cause. ${classes.found.toLocaleString("en-US")} got the right one, and ${classes.said_unknown} were left as unknown.` },
  { value: `${eight.true_claims_passed_pct.lowest}% or more`, label: `of true claims about eight students pass the first test, for every kind of mistake we tried.` },
  { value: `${eight.false_claims_passed_pct.worst}%`, label: `of false claims about eight students passed, in ${(eight.false_claims_passed_pct.cases * eight.trials_per_case).toLocaleString("en-US")} tries.` },
  { value: "95 a second", label: "signed messages checked and answered for 40 agents on one laptop with PostgreSQL. None were refused." },
];

export function ResultsSection() {
  return (
    <section id="results" className="scroll-mt-20 border-t border-foreground/10 py-24 lg:py-32">
      <div className="mx-auto max-w-[1400px] px-6 lg:px-12">
        <Reveal>
          <h2 className="font-display text-4xl leading-tight tracking-tight lg:text-6xl">
            A hundred made-up classes.<br /><span className="text-muted-foreground">Nobody was given the wrong cause.</span>
          </h2>
        </Reveal>
        <dl className="mt-14 grid gap-px border border-foreground/10 bg-foreground/10 md:grid-cols-2">
          {RESULTS.map((r, i) => (
            <Reveal key={r.label} delay={(i % 2) * 100} className="flex flex-col bg-background p-8 lg:p-12">
              <dd className="font-display text-5xl tracking-tight lg:text-6xl">{r.value}</dd>
              <dt className="mt-4 max-w-md text-lg leading-relaxed text-muted-foreground">{r.label}</dt>
            </Reveal>
          ))}
        </dl>
        <p className="mt-6 text-sm text-muted-foreground">Run <code className="font-mono text-foreground">foretell measure</code> to get the first three yourself. The last was measured on one laptop with PostgreSQL in Docker.</p>
      </div>
    </section>
  );
}
