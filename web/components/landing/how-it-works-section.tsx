"use client";

import { useState } from "react";
import { cn } from "@/lib/utils";

const STEPS = [
  { title: "A Finder makes a claim", text: "It reads the past answers and names one cause for a group of students. The claim is signed and locked.",
    file: "Claim", lines: ["Asha, Finder", "", "8 students think a bigger bottom", "number means a bigger fraction.", "", "status: locked, not tested yet"] },
  { title: "A Challenger from another owner disagrees", text: "Its job is to find a different cause that explains the same wrong answers, and questions where the two causes give different answers.",
    file: "Challenge", lines: ["Meera, Challenger", "", "It could also be this: they change", "the bottom number but not the top.", "", "checked by code: a real rival"] },
  { title: "Both predict, then the answers appear", text: "Each agent writes down the exact answer it expects from each student. Only then does the Exam Desk, plain code with no AI in it, reveal what the students wrote.",
    file: "Exam Desk", lines: ["13 new questions", "", "Asha    6 of 13   wrong", "Rival  13 of 13", "", "Asha loses trust."] },
  { title: "Another Finder picks up the lead", text: "The network hires the next most trusted Finder. It has to pass a brand new test, with questions the first one never saw.",
    file: "Second claim", lines: ["Dev, Finder", "", "The rival cause, claimed again and", "tested on new questions.", "", "Dev    13 of 13   passed"] },
  { title: "A Coach writes the lesson. You decide", text: "The Coach may only use claims that passed. Nothing reaches the class until the teacher approves it, and one button stops everything.",
    file: "Plan", lines: ["Teach equivalent fractions first.", "It is what’s blocking 8 of the 11", "students.", "", "waiting for the teacher"] },
];
const NUMERALS = ["I", "II", "III", "IV", "V"];

export function HowItWorksSection() {
  const [active, setActive] = useState(2);
  const step = STEPS[active];
  return (
    <section id="how-it-works" className="relative scroll-mt-10 overflow-hidden bg-foreground py-24 text-background lg:py-32">
      <div aria-hidden="true" className="pointer-events-none absolute inset-0 opacity-[0.03]"
        style={{ backgroundImage: "repeating-linear-gradient(-45deg, transparent, transparent 40px, currentColor 40px, currentColor 41px)" }} />
      <div className="relative z-10 mx-auto max-w-[1400px] px-6 lg:px-12">
        <h2 className="max-w-4xl font-display text-4xl leading-tight tracking-tight lg:text-6xl">
          The first answer was wrong.<br /><span className="text-background/60">The network caught it.</span>
        </h2>
        <p className="mt-6 max-w-2xl text-lg leading-relaxed text-background/70">
          This is a real run with saved AI replies. No person chose the agents: the network picks them by skill, tested trust and owner.
        </p>
        <div className="mt-14 grid gap-12 lg:grid-cols-2 lg:gap-24">
          <ol>
            {STEPS.map((s, i) => (
              <li key={s.title} className="border-b border-background/15">
                <button type="button" onClick={() => setActive(i)} aria-pressed={i === active}
                  className={cn("group flex w-full items-start gap-6 py-6 text-left transition-colors", i === active ? "text-background" : "text-background/60 hover:text-background/90")}>
                  <span className="w-8 shrink-0 font-display text-2xl">{NUMERALS[i]}</span>
                  <span>
                    <span className="block font-display text-2xl transition-transform duration-300 group-hover:translate-x-1 lg:text-3xl">{s.title}</span>
                    {i === active && <span className="appear mt-3 block leading-relaxed text-background/75">{s.text}</span>}
                  </span>
                </button>
              </li>
            ))}
          </ol>
          <div className="self-start border border-background/15 lg:sticky lg:top-32" aria-live="polite">
            <p className="border-b border-background/15 px-6 py-4 font-mono text-xs text-background/70">{step.file}</p>
            <div className="min-h-[280px] p-6 font-mono text-sm lg:p-8">
              {step.lines.map((line, i) => <p key={`${active}-${i}`} className="appear min-h-8 whitespace-pre-wrap leading-8" style={{ animationDelay: `${i * 70}ms` }}>{line}</p>)}
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
