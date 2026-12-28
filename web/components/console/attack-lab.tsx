"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { api, useAction } from "@/lib/api";
import type { AttackInfo, Reference, Report } from "@/lib/types";
import { cn } from "@/lib/utils";
import { Heading, Problem } from "./parts";

export function AttackLab({ reference, saved }: { reference: Reference; saved: boolean }) {
  const [reports, setReports] = useState<Record<string, Report>>({});
  const [running, setRunning] = useState("");
  const { error, run } = useAction();
  const attack = (id: string, without_defence: boolean) => {
    setRunning(id);
    run(async () => {
      const report = await api<Report>(`/attacks/${id}`, { without_defence });
      setReports((old) => ({ ...old, [`${id}:${without_defence}`]: report }));
    }).finally(() => setRunning(""));
  };
  const group = (required: boolean) => reference.attacks.filter((a) => a.required === required).map((a) => (
    <AttackCard key={a.id} attack={a} reports={[reports[`${a.id}:false`], reports[`${a.id}:true`]].filter((r) => r !== undefined)} busy={running !== ""} running={running === a.id} start={attack} />
  ));
  return (
    <div>
      <Heading eyebrow="Attack lab" title="Try to cheat it.">
        {saved
          ? "Each button shows the saved result of a real attack on this network. An attack ends the same way every time, and running Foretell yourself runs it live."
          : "Each button runs the real attack on a fresh copy of the network, so your class is never touched."}{" "}
        Switch a defence off to see what it was stopping.
      </Heading>
      <Problem>{error}</Problem>
      <div className="mt-6 space-y-6">{group(true)}</div>
      <h2 className="mb-6 mt-16 font-display text-3xl">Five more we tried ourselves</h2>
      <div className="space-y-6">{group(false)}</div>
    </div>
  );
}

function AttackCard({ attack, reports, busy, running, start }: {
  attack: AttackInfo; reports: Report[]; busy: boolean; running: boolean; start: (id: string, without: boolean) => void;
}) {
  return (
    <article className="border border-foreground/15 bg-card">
      <div className="flex flex-col gap-5 p-6 lg:flex-row lg:items-center lg:justify-between lg:p-8">
        <div>
          <h3 className="font-display text-3xl">{attack.title}</h3>
          <p className="mt-1 text-muted-foreground">Defence: {attack.defence}.</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button className="h-11 rounded-full px-6" disabled={busy} onClick={() => start(attack.id, false)}>{running ? "Attacking…" : "Attack"}</Button>
          {attack.can_switch_off && <Button variant="outline" className="h-11 rounded-full px-6" disabled={busy} onClick={() => start(attack.id, true)}>Attack with the defence off</Button>}
        </div>
      </div>
      <div aria-live="polite" className={cn("grid grid-cols-[minmax(0,1fr)]", reports.length > 1 && "gap-px bg-foreground/10 lg:grid-cols-2")}>
        {reports.map((r) => <Outcome key={JSON.stringify(r)} report={r} wide={reports.length === 1} />)}
      </div>
    </article>
  );
}

function Outcome({ report, wide }: { report: Report; wide: boolean }) {
  return (
    <div className="appear border-t border-foreground/10 bg-card">
      <p className={cn("flex flex-wrap items-baseline justify-between gap-x-6 px-6 py-4 font-display text-3xl lg:px-8", report.got_through ? "bg-pen text-background" : "bg-tick text-background")}>
        {report.got_through ? "It got through" : "Attack failed"}
        <span className="font-sans text-sm">{report.defence_on ? "Defence on" : "Defence switched off"}{report.saved && ", saved run"}</span>
      </p>
      <div className={cn("grid grid-cols-[minmax(0,1fr)] gap-8 p-6 lg:p-8", wide && "lg:grid-cols-[minmax(0,1fr)_340px]")}>
        <ol className="space-y-4 text-sm">
          {report.steps.map((s, i) => (
            <li key={i} className={cn("appear border-l-2 pl-4", s.stopped === null ? "border-foreground/20" : s.stopped ? "border-tick" : "border-pen")} style={{ animationDelay: `${i * 160}ms` }}>
              <span className="block"><span className="text-muted-foreground">Tried: </span>{s.tried}</span>
              <span className="mt-1 block"><span className="text-muted-foreground">Network: </span>{s.response}</span>
              {s.stopped !== null && <span className={cn("mt-1 block text-xs font-medium", s.stopped ? "text-tick" : "text-pen")}>{s.stopped ? "Stopped" : "Got through"}</span>}
            </li>
          ))}
        </ol>
        <div>
          <h4 className="font-display text-2xl">What it did to trust</h4>
          <ul className="mt-3 divide-y divide-foreground/10 border-y border-foreground/10 text-sm">
            {report.reputation.map((r) => (
              <li key={r.agent + r.why} className="py-3">
                <span className="flex items-baseline justify-between gap-4">
                  <span className="font-medium">{r.agent}</span>
                  <span className={cn("font-display text-3xl tabular-nums", r.after < r.before && "text-pen")}>{r.before} → {r.after}</span>
                </span>
                <span className="mt-1 block text-xs text-muted-foreground">{r.why}</span>
              </li>
            ))}
          </ul>
          {report.defence_on && <p className="mt-5 leading-relaxed"><strong className="font-medium">The rule behind it.</strong> {report.note}</p>}
        </div>
      </div>
    </div>
  );
}
