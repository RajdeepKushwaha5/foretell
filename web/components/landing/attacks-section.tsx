import attacks from "@/lib/attacks.json";
import { Reveal } from "./reveal";

const PICK: Record<string, number> = { impersonation: 4, "fake-reviews": 1, "bad-work": 1 };

export function AttacksSection() {
  return (
    <section id="attacks" className="scroll-mt-20 py-24 lg:py-32">
      <div className="mx-auto max-w-[1400px] px-6 lg:px-12">
        <Reveal>
          <h2 className="font-display text-4xl leading-tight tracking-tight lg:text-6xl">
            We attacked it ourselves.<br /><span className="text-muted-foreground">Here is what the network did.</span>
          </h2>
        </Reveal>
        <div className="mt-14 divide-y divide-foreground/10 border-y border-foreground/10">
          {attacks.filter((a) => a.required).map((a) => {
            const step = a.steps[PICK[a.id]];
            return (
              <Reveal key={a.id} className="grid gap-6 py-10 lg:grid-cols-[1fr_1.4fr_1fr] lg:gap-12">
                <h3 className="font-display text-3xl">{a.title}</h3>
                <div className="space-y-3 leading-relaxed">
                  <p>{step.tried}{/[.?!]$/.test(step.tried) ? "" : "."}</p>
                  <p className="border-l-2 border-tick pl-4 text-muted-foreground">{step.response}</p>
                </div>
                <dl className="space-y-2">
                  {a.reputation.slice(0, 2).map((r) => (
                    <div key={r.agent} className="flex items-baseline justify-between gap-4 border-b border-foreground/10 pb-2">
                      <dt>{r.agent}</dt>
                      <dd className="font-mono text-sm tabular-nums">trust <span className={r.after < r.before ? "text-pen" : ""}>{r.before} → {r.after}</span></dd>
                    </div>
                  ))}
                </dl>
              </Reveal>
            );
          })}
        </div>
        <Reveal className="mt-10 max-w-3xl text-lg leading-relaxed text-muted-foreground">
          Run all eight attacks yourself in the attack lab. Six have a switch: turn the defence off and the same attack gets through, so you can see what it was stopping.
        </Reveal>
      </div>
    </section>
  );
}
