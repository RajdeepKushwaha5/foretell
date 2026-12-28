"use client";

import { useEffect, useState } from "react";
import { cn } from "@/lib/utils";

/** Six of the thirteen questions from one real run with saved AI replies. */
const ROWS = [
  { student: "S10", options: "2/7 or 2/8", dev: "2/8", rival: "2/7", wrote: "2/7" },
  { student: "S18", options: "2/6 or 4/5", dev: "2/6", rival: "4/5", wrote: "4/5" },
  { student: "S09", options: "1/4 or 1/6", dev: "1/6", rival: "1/4", wrote: "1/4" },
  { student: "S07", options: "1/2 or 1/7", dev: "1/7", rival: "1/2", wrote: "1/2" },
  { student: "S24", options: "1/2 or 3/7", dev: "3/7", rival: "3/7", wrote: "3/7" },
  { student: "S08", options: "2/6 or 2/4", dev: "2/6", rival: "2/4", wrote: "2/4" },
];
const STEP_MS = 750;
const HOLD_STEPS = 9;
const LAST = ROWS.length + 1;

/** The answers appear one by one, after both agents have already committed. */
export function PredictionSheet() {
  const [step, setStep] = useState(0);
  useEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      setStep(LAST);
      return;
    }
    const timer = setInterval(() => setStep((s) => (s >= LAST + HOLD_STEPS ? 0 : s + 1)), STEP_MS);
    return () => clearInterval(timer);
  }, []);

  return (
    <figure className="border border-foreground bg-card shadow-[10px_10px_0_0_var(--foreground)]">
      <figcaption className="flex items-baseline justify-between border-b border-foreground/15 px-5 py-4 lg:px-7">
        <span className="font-display text-2xl">Which fraction is bigger?</span>
        <span className="text-sm text-muted-foreground">class 7B</span>
      </figcaption>
      <table className="w-full text-left text-sm sm:text-base">
        <thead>
          <tr className="border-b border-foreground/10 text-xs text-muted-foreground">
            {["Question", "Dev says", "Rival says", "Student wrote"].map((h) => <th key={h} className="px-3 py-3 font-normal first:pl-5 last:pr-5 lg:first:pl-7">{h}</th>)}
          </tr>
        </thead>
        <tbody className="font-mono tabular-nums">
          {ROWS.map((r, i) => {
            const shown = step > i;
            const hit = r.dev === r.wrote;
            return (
              <tr key={r.student} className="border-b border-foreground/5">
                <td className="py-3 pl-5 pr-3 lg:pl-7"><span className="hidden text-muted-foreground sm:inline">{r.student} </span>{r.options}</td>
                <td className={cn("px-3 py-3 transition-colors duration-500", shown && (hit ? "text-tick" : "text-pen line-through"))}>{r.dev}</td>
                <td className={cn("px-3 py-3 transition-colors duration-500", shown && "text-tick")}>{r.rival}</td>
                <td className="py-3 pl-3 pr-5">
                  <span className={cn("inline-block min-w-12 px-2 text-center transition-all duration-500", shown ? "bg-foreground text-background" : "bg-foreground/10 text-transparent")}>{r.wrote}</span>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <div className={cn("grid grid-cols-2 gap-px bg-foreground/10 transition-opacity duration-500", step >= LAST ? "opacity-100" : "opacity-0")}>
        <p className="bg-pen px-5 py-4 text-background lg:px-7"><span className="font-display text-3xl">5 of 13</span><span className="block text-sm">Dev’s claim is wrong</span></p>
        <p className="bg-tick px-5 py-4 text-background lg:px-7"><span className="font-display text-3xl">12 of 13</span><span className="block text-sm">The rival knew</span></p>
      </div>
    </figure>
  );
}
