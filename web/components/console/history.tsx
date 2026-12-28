"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { api, useAction, useLive } from "@/lib/api";
import type { Check, Record_ } from "@/lib/types";
import { cn } from "@/lib/utils";
import { clock, Empty, Heading, Problem } from "./parts";

const PAGE = 100;

export function HistoryView() {
  const [refused, setRefused] = useState(false);
  const [limit, setLimit] = useState(PAGE);
  const [check, setCheck] = useState<Check | null>(null);
  const { data, error } = useLive<Record_[]>(`/history?limit=${limit}${refused ? "&action=refused" : ""}`, 4000);
  const { busy, error: failed, run } = useAction();
  return (
    <div>
      <Heading eyebrow="History" title="Everything that happened, and why.">
        Each record is chained to the one before it. The check below works out every score and every trust number again from the saved answers.
      </Heading>
      <div className="flex flex-wrap gap-2">
        <Button className="h-11 rounded-full px-6" disabled={busy} onClick={() => run(async () => setCheck(await api<Check>("/verify")))}>{busy ? "Checking…" : "Check everything again"}</Button>
        <Button variant="outline" className="h-11 rounded-full px-6" aria-pressed={refused} onClick={() => { setRefused(!refused); setLimit(PAGE); }}>{refused ? "Show all records" : "Show only refused messages"}</Button>
      </div>
      <div aria-live="polite">
        {check && (
          <div className={cn("appear mt-4 border px-4 py-3", check.ok ? "border-tick bg-tick-soft text-tick" : "border-pen bg-pen-soft text-pen")}>
            {check.ok
              ? `Everything matches: ${check.history_records} records, ${check.claims_tested_again} claims tested again, ${check.results_counted} results counted.`
              : <ul>{check.problems.map((p) => <li key={p}>{p}</li>)}</ul>}
          </div>
        )}
      </div>
      <Problem>{error?.message ?? failed}</Problem>
      {data?.length === 0 && <div className="mt-8"><Empty>No message has been refused.</Empty></div>}
      <ol className="mt-8 divide-y divide-foreground/10 border-y border-foreground/10">
        {data?.map((r) => (
          <li key={r.number} className="grid gap-x-5 gap-y-1 py-3 text-sm sm:grid-cols-[4rem_6rem_8rem_minmax(0,1fr)_7rem]">
            <span className="font-mono text-xs text-muted-foreground">#{r.number}</span>
            <time className="font-mono text-xs text-muted-foreground">{clock(r.at)}</time>
            <span className="font-medium">{r.actor}</span>
            <span className={cn("break-words", r.action === "refused" && "text-pen")}>{r.reason}</span>
            <span className="font-mono text-xs text-muted-foreground" title={r.hash}>{r.hash.slice(0, 10)}</span>
          </li>
        ))}
      </ol>
      {data && data.length === limit && limit < 200 && <Button variant="outline" className="mt-6 rounded-full" onClick={() => setLimit(200)}>Show more</Button>}
    </div>
  );
}
