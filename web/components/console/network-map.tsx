"use client";

import { useLive } from "@/lib/api";
import type { Agent, Candidate, Job } from "@/lib/types";
import { cn } from "@/lib/utils";

const COLUMNS = [
  { skill: "diagnose.fractions", name: "Finders", x: 300 },
  { skill: "challenge.fractions", name: "Challengers", x: 560 },
  { skill: "coach.fractions", name: "Coaches", x: 940 },
];
const TEACHER = { x: 80, y: 220 };
const DESK = { x: 755, y: 220 };
const TOP = 90;
const BOTTOM = 380;
const RADIUS = 24;
const RING = 2 * Math.PI * (RADIUS + 5);
const MOVING = ["FINDING_CAUSE", "NEEDS_CHALLENGER", "CHALLENGING", "PREDICTING", "NEEDS_COACH", "WRITING_LESSON"];

type Point = { x: number; y: number };
type Tone = "plain" | "good" | "bad";
type Edge = { from: Point; to: Point; tone: Tone; live: boolean; back?: boolean };
type Verdict = { good: boolean; score: string };

/** The whole network as a picture: who was looked at, who was hired, and how their predictions did. */
export function NetworkMap({ job }: { job: Job }) {
  const { data: agents } = useLive<Agent[]>("/agents", 2000);
  if (!agents) return <div className="mb-10 min-h-[430px] bg-foreground" />;

  const places = placeAgents(agents);
  const looked = lastSearches(job);
  const verdicts = finderVerdicts(job);
  const working = MOVING.includes(job.state) ? workerNow(job) : null;
  const last = job.history.at(-1);

  return (
    <section aria-label="The network" className="mb-10 overflow-hidden bg-foreground text-background">
      <div className="overflow-x-auto" tabIndex={0} role="group" aria-label="Map of the agents. The list on this page says the same in words">
        <svg viewBox="0 0 1100 460" className="block w-full min-w-[860px]" aria-hidden="true">
          <defs>
            <pattern id="dots" width="22" height="22" patternUnits="userSpaceOnUse"><circle cx="1" cy="1" r="1" fill="currentColor" opacity="0.13" /></pattern>
          </defs>
          <rect width="1100" height="460" fill="url(#dots)" />
          {COLUMNS.map((c) => <text key={c.skill} x={c.x} y="36" textAnchor="middle" className="fill-background/60 font-mono text-[11px]">{c.name}</text>)}
          {edges(job, agents, places, verdicts).map((e, i) => <Link key={i} edge={e} />)}
          <Place at={TEACHER} name="Teacher" note="asks and decides" on={job.state === "WAITING_FOR_TEACHER"} />
          <Place at={DESK} name="Exam Desk" note="fixed code, no AI" on={job.state === "PREDICTING"} square />
          {agents.map((a) => places.has(a.id) && (
            <Person key={a.id} agent={a} at={places.get(a.id)!} looked={looked.get(a.id)} verdict={verdicts.get(a.name)} on={working === a.name} />
          ))}
        </svg>
      </div>
      {last && (
        <p key={last.number} className="appear border-t border-background/15 px-6 py-4 font-display text-xl leading-snug lg:px-8 lg:text-2xl">{last.reason}</p>
      )}
    </section>
  );
}

function placeAgents(agents: Agent[]) {
  const places = new Map<string, Point>();
  for (const { skill, x } of COLUMNS) {
    const column = agents.filter((a) => a.skill === skill).sort((a, b) => a.name.localeCompare(b.name));
    const gap = column.length > 1 ? Math.min(150, (BOTTOM - TOP) / (column.length - 1)) : 0;
    const start = (TOP + BOTTOM - gap * (column.length - 1)) / 2;
    column.forEach((a, i) => places.set(a.id, { x, y: start + i * gap }));
  }
  return places;
}

/** For each agent, what the network said about it the last time it was considered. */
function lastSearches(job: Job) {
  const looked = new Map<string, Candidate>();
  for (const r of job.history) for (const c of r.body.candidates ?? []) looked.set(c.agent_id, c);
  return looked;
}

function finderVerdicts(job: Job) {
  const verdicts = new Map<string, Verdict>();
  for (const c of job.claims) {
    if (c.status !== "WRONG" && c.status !== "PASSED") continue;
    const known = verdicts.get(c.author);
    if (known && !known.good) continue;
    verdicts.set(c.author, { good: c.status === "PASSED", score: `${c.body.hits} of ${c.body.total}` });
  }
  return verdicts;
}

function workerNow(job: Job) {
  if (job.state === "FINDING_CAUSE" || job.state === "NEEDS_CHALLENGER") return job.finder;
  if (job.state === "CHALLENGING") return job.challenger;
  return job.state === "WRITING_LESSON" ? job.coach : null;
}

function edges(job: Job, agents: Agent[], places: Map<string, Point>, verdicts: Map<string, Verdict>): Edge[] {
  const byName = new Map(agents.map((a) => [a.name, places.get(a.id)]));
  const lines = new Map<string, Edge>();
  const add = (key: string, from: Point | undefined, to: Point | undefined, tone: Tone, live: boolean) => {
    if (from && to) lines.set(key, { from, to, tone, live });
  };
  const tone = (name: string): Tone => (verdicts.has(name) ? (verdicts.get(name)!.good ? "good" : "bad") : "plain");
  for (const r of job.history) {
    const hired = r.body.candidates?.find((c) => c.chosen);
    if (hired) {
      const from = byName.get(r.actor) ?? TEACHER;
      add(`${r.actor}>${hired.name}`, from, places.get(hired.agent_id), byName.has(r.actor) ? "plain" : tone(hired.name), MOVING.includes(job.state) && workerNow(job) === hired.name);
    }
    if (r.action === "predictions_locked") add(`${r.actor}>desk`, byName.get(r.actor), DESK, tone(r.actor), job.state === "PREDICTING");
  }
  const coach = job.coach ? byName.get(job.coach) : undefined;
  if (job.plan && coach) lines.set("plan", { from: coach, to: TEACHER, tone: "good", live: job.state === "WAITING_FOR_TEACHER", back: true });
  return [...lines.values()];
}

const STROKE: Record<Tone, string> = { plain: "stroke-background/45", good: "stroke-tick-bright", bad: "stroke-pen-bright" };

function Link({ edge: { from, to, tone, live, back } }: { edge: Edge }) {
  const bend = (to.x - from.x) / 2;
  const path = back
    ? `M${from.x} ${from.y} C${from.x - 60} 505 ${to.x + 40} 520 ${to.x} ${to.y + 78}`
    : `M${from.x} ${from.y} C${from.x + bend} ${from.y} ${to.x - bend} ${to.y} ${to.x} ${to.y}`;
  return (
    <g fill="none">
      <path d={path} className={cn("transition-colors duration-700", STROKE[tone])} strokeWidth="1.5" opacity={tone === "bad" ? 0.7 : 1} />
      {live && <path d={path} className="flow stroke-background" strokeWidth="3" strokeLinecap="round" />}
    </g>
  );
}

function Place({ at, name, note, on, square }: { at: Point; name: string; note: string; on: boolean; square?: boolean }) {
  const size = 58;
  return (
    <g>
      {on && <circle cx={at.x} cy={at.y} r="44" className="ripple fill-none stroke-background" />}
      <rect x={at.x - size / 2} y={at.y - size / 2} width={size} height={size} rx={square ? 4 : size / 2}
        className={cn("transition-colors duration-500", on ? "fill-background stroke-background" : "fill-foreground stroke-background/60")} strokeWidth="1.5" />
      <text x={at.x} y={at.y + 8} textAnchor="middle" className={cn("font-display text-[24px]", on ? "fill-foreground" : "fill-background")}>{square ? "=" : "T"}</text>
      <text x={at.x} y={at.y + 52} textAnchor="middle" className="map-label fill-background font-display text-[19px]">{name}</text>
      <text x={at.x} y={at.y + 69} textAnchor="middle" className="map-label fill-background/65 text-[11px]">{note}</text>
    </g>
  );
}

function Person({ agent, at, looked, verdict, on }: { agent: Agent; at: Point; looked?: Candidate; verdict?: Verdict; on: boolean }) {
  const hired = looked?.chosen || verdict !== undefined;
  const text = at.x + RADIUS + 14;
  return (
    <g className="transition-opacity duration-700" opacity={looked && !hired ? 0.6 : 1}>
      {on && <circle cx={at.x} cy={at.y} r="40" className="ripple fill-none stroke-background" />}
      <circle cx={at.x} cy={at.y} r={RADIUS + 5} className="fill-foreground stroke-background/15" strokeWidth="3" />
      <circle cx={at.x} cy={at.y} r={RADIUS + 5} strokeWidth="3" strokeDasharray={`${(RING * agent.trust) / 100} ${RING}`} transform={`rotate(-90 ${at.x} ${at.y})`}
        className={cn("fill-none transition-all duration-1000", verdict ? (verdict.good ? "stroke-tick-bright" : "stroke-pen-bright") : "stroke-background")} />
      <circle cx={at.x} cy={at.y} r={RADIUS - 2} className={cn("transition-colors duration-500", on ? "fill-background" : hired ? "fill-background/25" : "fill-background/10")} />
      <text x={at.x} y={at.y + 5} textAnchor="middle" className={cn("font-mono text-[12px]", on ? "fill-foreground" : "fill-background")}>{agent.trust.toFixed(0)}</text>
      <text x={text} y={at.y - 5} className="map-label fill-background font-display text-[21px]">{agent.name}</text>
      <text x={text} y={at.y + 10} className="map-label fill-background/65 text-[11px]">{agent.owner_name}</text>
      <text x={text} y={at.y + 25} className={cn("map-label text-[11px] font-medium", verdict ? (verdict.good ? "fill-tick-bright" : "fill-pen-bright") : "fill-background/80")}>
        {verdict ? `${verdict.score} right` : looked ? shortReason(looked) : ""}
      </text>
    </g>
  );
}

function shortReason({ chosen, reason }: Candidate) {
  if (chosen) return "Hired";
  if (reason.startsWith("Same owner")) return "No: same owner";
  if (reason.startsWith("Trust")) return "No: not enough trust";
  if (reason.startsWith("Suitable")) return "Ranked lower";
  return reason.startsWith("Already") ? "Replaced" : "Not suitable";
}
