import { Reveal } from "./reveal";

const PAPERS = [
  { count: "Eight students wrote", answer: "2/6", working: "1/2 + 1/3 = 2/6", why: "They changed the bottom number but forgot the top.", teach: "Teach equivalent fractions first" },
  { count: "Three students wrote", answer: "2/5", working: "1/2 + 1/3 = 2/5", why: "They added straight across, top with top and bottom with bottom.", teach: "Teach why the bottoms must match" },
];

export function ProblemSection() {
  return (
    <section id="problem" className="scroll-mt-20 border-t border-foreground/10 py-24 lg:py-32">
      <div className="mx-auto max-w-[1400px] px-6 lg:px-12">
        <Reveal>
          <h2 className="font-display text-4xl leading-tight tracking-tight lg:text-6xl">
            Same red cross.<br /><span className="text-muted-foreground">Two different problems.</span>
          </h2>
        </Reveal>
        <div className="mt-14 grid gap-px border border-foreground/10 bg-foreground/10 lg:grid-cols-2">
          {PAPERS.map((p, i) => (
            <Reveal key={p.answer} delay={i * 120} className="bg-card p-8 lg:p-12">
              <p className="text-muted-foreground">{p.count}</p>
              <p className="mt-2 font-display text-7xl text-pen lg:text-8xl"><span className="sr-only">{p.working}</span><span aria-hidden="true">{p.answer} ✗</span></p>
              <p className="mt-8 text-xl leading-snug">{p.why}</p>
              <p className="mt-3 inline-block border-b border-tick pb-1 text-tick">{p.teach}</p>
            </Reveal>
          ))}
        </div>
        <Reveal className="mt-12 max-w-3xl text-xl leading-relaxed text-muted-foreground">
          Ask an AI why a class is stuck and you’ll get a confident answer, right or wrong. Foretell makes the agent bet on it: if you
          know why, tell me exactly what this student writes on a question nobody has seen yet.
        </Reveal>
      </div>
    </section>
  );
}
