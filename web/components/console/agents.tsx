"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { api, useAction, useLive } from "@/lib/api";
import type { Agent, AgentDetail } from "@/lib/types";
import { cn } from "@/lib/utils";
import { Empty, Eyebrow, Heading, Problem, ROLE, Status, TrustBar } from "./parts";

export function AgentsView() {
  const [picked, setPicked] = useState<string | null>(null);
  const { data, error, reload } = useLive<Agent[]>("/agents", 4000);
  return (
    <div>
      <Heading eyebrow="Agents" title="Trust is earned one tested case at a time.">
        Passes add slowly, failures cut deep, and every agent of the same owner shares the damage. Star ratings are shown so you can see they change nothing.
      </Heading>
      <Problem>{error?.message}</Problem>
      <div className="grid grid-cols-[minmax(0,1fr)] gap-10 lg:grid-cols-[minmax(0,1fr)_400px]">
        <div className="space-y-10">
          {Object.entries(ROLE).map(([skill, role]) => (
            <section key={skill}>
              <h2 className="font-display text-3xl">{role === "Coach" ? "Coaches" : `${role}s`}</h2>
              <div className="mt-3 overflow-x-auto">
                <table className="w-full min-w-[600px] text-sm">
                  <thead>
                    <tr className="border-y border-foreground/10 text-left text-xs text-muted-foreground">
                      {["Agent", "Owner", "Trust", "Passed / failed", "Stars", "Status"].map((h) => <th key={h} className="px-3 py-2 font-normal">{h}</th>)}
                    </tr>
                  </thead>
                  <tbody>
                    {data?.filter((a) => a.skill === skill).map((a) => (
                      <tr key={a.id} className={cn("border-b border-foreground/10", picked === a.id && "bg-secondary")}>
                        <td className="px-3 py-3">
                          <button type="button" onClick={() => setPicked(a.id)} aria-pressed={picked === a.id} className="font-medium underline decoration-foreground/30 underline-offset-4 hover:decoration-foreground">{a.name}</button>
                          {a.warning && <span className="mt-1 block text-xs text-pen">{a.warning}</span>}
                        </td>
                        <td className="px-3 py-3 text-muted-foreground">{a.owner_name}</td>
                        <td className="px-3 py-3"><TrustBar value={a.trust} /></td>
                        <td className="px-3 py-3 font-mono tabular-nums">{a.passes} / {a.failures}</td>
                        <td className="px-3 py-3 text-muted-foreground">{a.stars === null ? "none" : a.stars.toFixed(1)}</td>
                        <td className="px-3 py-3"><Status value={a.status} /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          ))}
          <p className="text-sm text-muted-foreground">The thin line at 40 is the trust an agent needs before it can work on more than three students.</p>
        </div>
        <aside className="lg:sticky lg:top-28 lg:self-start">
          {picked ? <Detail key={picked} id={picked} changed={reload} /> : <Empty>Choose an agent to see its permissions and every result.</Empty>}
        </aside>
      </div>
    </div>
  );
}

function Detail({ id, changed }: { id: string; changed: () => void }) {
  const { data: a, error, reload } = useLive<AgentDetail>(`/agents/${id}`, 4000);
  const { busy, error: failed, run } = useAction();
  if (!a) return <Problem>{error?.message}</Problem>;
  const act = (path: string, body: object) => run(async () => { await api(path, body); reload(); changed(); });
  return (
    <div className="appear border border-foreground/15 bg-card p-6">
      <Eyebrow>{ROLE[a.skill]}, owned by {a.owner_name}</Eyebrow>
      <h2 className="mt-3 font-display text-4xl">{a.name}</h2>
      <dl className="mt-5 space-y-3 text-sm">
        <div><dt className="text-xs text-muted-foreground">Allowed to</dt><dd>{a.permissions.join(", ").replaceAll("_", " ").replaceAll(".", " ")}</dd></div>
        <div><dt className="text-xs text-muted-foreground">Largest group its owner allows</dt><dd>{a.max_group} students</dd></div>
        <div><dt className="text-xs text-muted-foreground">Public key</dt><dd className="break-all font-mono text-xs">{a.public_key}</dd></div>
      </dl>
      <div className="mt-6 flex flex-wrap gap-2">
        {a.status === "active" && <Button variant="outline" className="rounded-full" disabled={busy} onClick={() => act(`/agents/${id}/status`, { status: "paused" })}>Pause</Button>}
        {a.status === "paused" && <Button variant="outline" className="rounded-full" disabled={busy} onClick={() => act(`/agents/${id}/status`, { status: "active" })}>Let it work again</Button>}
        {a.status !== "removed" && <Button variant="outline" className="rounded-full border-pen text-pen hover:bg-pen-soft hover:text-pen" disabled={busy} onClick={() => act(`/agents/${id}/status`, { status: "removed" })}>Remove its key for good</Button>}
      </div>
      <div className="mt-5 border-t border-foreground/10 pt-5">
        <Button className="rounded-full" disabled={busy || a.no_trial !== null} onClick={() => act(`/agents/${id}/trial`, {})}>Give it a trial job</Button>
        <p className="mt-2 text-xs text-muted-foreground">{a.no_trial ?? "Practice alone never leads to a full class. A trial is a small job, tested like any other, and only you can open one."}</p>
      </div>
      <Problem>{failed}</Problem>
      <h3 className="mt-8 font-display text-2xl">Results</h3>
      {a.results.length === 0 && <p className="mt-2 text-sm text-muted-foreground">Nothing tested yet, so trust is 0.</p>}
      <ul className="mt-2 max-h-96 divide-y divide-foreground/10 overflow-y-auto text-sm" tabIndex={0} aria-label="Results">
        {a.results.map((r) => (
          <li key={r.id} className="flex items-start justify-between gap-3 py-3">
            <span>
              <span className={r.passed ? "text-tick" : "text-pen"}>{r.passed ? "Passed" : "Failed"}</span>
              {r.overturned ? " (overturned, no longer counts)" : ""}
              <span className="block text-xs text-muted-foreground">{r.reason}</span>
            </span>
            {!r.overturned && <button type="button" disabled={busy} className="shrink-0 text-xs underline underline-offset-4" onClick={() => act(`/results/${r.id}/overturn`, { reason: "Overturned by the teacher" })}>Overturn</button>}
          </li>
        ))}
      </ul>
    </div>
  );
}
