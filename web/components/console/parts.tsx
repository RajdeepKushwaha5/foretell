import { cn } from "@/lib/utils";

export function Eyebrow({ children, className }: { children: React.ReactNode; className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-3 font-mono text-xs text-muted-foreground", className)}>
      <span className="h-px w-6 bg-current opacity-50" aria-hidden="true" />
      {children}
    </span>
  );
}

export function Heading({ eyebrow, title, children }: { eyebrow: string; title: string; children?: React.ReactNode }) {
  return (
    <div className="mb-8 max-w-3xl">
      <Eyebrow>{eyebrow}</Eyebrow>
      <h1 className="mt-3 text-balance font-display text-4xl leading-[1.05] tracking-tight lg:text-5xl">{title}</h1>
      {children && <p className="mt-4 text-lg leading-relaxed text-muted-foreground">{children}</p>}
    </div>
  );
}

const TONES: Record<string, string> = {
  PASSED: "border-tick text-tick bg-tick-soft",
  APPROVED: "border-tick text-tick bg-tick-soft",
  active: "border-tick text-tick bg-tick-soft",
  WRONG: "border-pen text-pen bg-pen-soft",
  REJECTED: "border-pen text-pen bg-pen-soft",
  RECALLED: "border-pen text-pen bg-pen-soft",
  FLAGGED: "border-pen text-pen bg-pen-soft",
  removed: "border-pen text-pen bg-pen-soft",
};
const WORDS: Record<string, string> = {
  LOCKED: "Locked, not tested yet", PASSED: "Passed its prediction test", WRONG: "Wrong", UNCLEAR: "Unclear",
  OLD: "Old, needs a new test", RECALLED: "Taken back", FLAGGED: "Built on something taken back",
  WAITING: "Waiting for the teacher", APPROVED: "Approved", REJECTED: "Rejected", DROPPED: "Dropped",
  active: "Active", paused: "Paused", removed: "Key removed",
};

export function Status({ value }: { value: string }) {
  return (
    <span className={cn("inline-block whitespace-nowrap border px-2 py-0.5 text-xs font-medium",
      TONES[value] ?? "border-foreground/20 bg-secondary text-foreground")}>
      {WORDS[value] ?? value}
    </span>
  );
}

export function Problem({ children }: { children: React.ReactNode }) {
  if (!children) return null;
  return <p role="alert" className="mt-3 border-l-2 border-pen bg-pen-soft px-3 py-2 text-sm text-pen">{children}</p>;
}

export function Empty({ children }: { children: React.ReactNode }) {
  return <p className="border border-dashed border-foreground/20 px-6 py-10 text-center text-muted-foreground">{children}</p>;
}

export function TrustBar({ value }: { value: number }) {
  return (
    <span className="flex items-center gap-3">
      <span className="relative h-1.5 w-24 bg-foreground/10" aria-hidden="true">
        <span className="absolute inset-y-0 left-0 bg-foreground transition-all duration-700" style={{ width: `${value}%` }} />
        <span className="absolute -inset-y-1 left-[40%] w-px bg-foreground/40" />
      </span>
      <span className="font-mono text-sm tabular-nums">{value.toFixed(1)}</span>
    </span>
  );
}

export const ROLE: Record<string, string> = {
  "diagnose.fractions": "Finder", "challenge.fractions": "Challenger", "coach.fractions": "Coach",
};

export function clock(at: number) {
  return new Date(at * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}
