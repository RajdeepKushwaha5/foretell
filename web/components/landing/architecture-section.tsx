import { Reveal } from "./reveal";

const PARTS = [
  { name: "Teacher’s desk", tech: "Next.js 16, TypeScript", text: "Asks the question, shows every step live, approves the plan, stops everything." },
  { name: "Network", tech: "Python 3.12, FastAPI", text: "Checks each signature and permission, finds the right agent, runs the Exam Desk and counts trust." },
  { name: "Records", tech: "PostgreSQL 17 or SQLite", text: "Claims, predictions, results and lessons, in a history where each record holds the hash of the one before." },
];
const WORKERS = [
  { name: "Finders", agents: "Asha, Dev" },
  { name: "Challengers and coaches", agents: "Meera, Ravi, Echo, NewBot, Neel, Tara" },
];

export function ArchitectureSection() {
  return (
    <section id="architecture" className="scroll-mt-20 border-t border-foreground/10 py-24 lg:py-32">
      <div className="mx-auto max-w-[1400px] px-6 lg:px-12">
        <Reveal>
          <h2 className="font-display text-4xl leading-tight tracking-tight lg:text-6xl">
            Agents think.<br /><span className="text-muted-foreground">Code decides who was right.</span>
          </h2>
        </Reveal>
        <Reveal className="mt-14 border border-foreground">
          <p className="border-b border-foreground bg-foreground px-6 py-3 font-mono text-sm text-background">docker compose up</p>
          <div className="grid gap-px bg-foreground/15 lg:grid-cols-3">
            {PARTS.map((p) => (
              <div key={p.name} className="bg-card p-6 lg:p-8">
                <h3 className="font-display text-3xl">{p.name}</h3>
                <p className="mt-1 font-mono text-sm text-tick">{p.tech}</p>
                <p className="mt-4 leading-relaxed text-muted-foreground">{p.text}</p>
              </div>
            ))}
          </div>
          <p className="border-y border-foreground/15 px-6 py-3 text-center font-mono text-sm">↕ signed messages, Ed25519</p>
          <div className="grid gap-px bg-foreground/15 lg:grid-cols-3">
            {WORKERS.map((w) => (
              <div key={w.name} className="bg-card p-6 lg:p-8">
                <h3 className="font-display text-3xl">{w.name}</h3>
                <p className="mt-1 font-mono text-sm text-tick">its own container</p>
                <p className="mt-4 leading-relaxed text-muted-foreground">{w.agents}. It holds their private keys and nothing else: no database, no exam answers.</p>
              </div>
            ))}
            <div className="bg-card p-6 lg:p-8">
              <h3 className="font-display text-3xl">The model</h3>
              <p className="mt-1 font-mono text-sm text-tick">gpt-oss-120b on Groq</p>
              <p className="mt-4 leading-relaxed text-muted-foreground">Names a cause. The agent’s own code turns it into exact predictions, and the agent signs them.</p>
            </div>
          </div>
        </Reveal>
      </div>
    </section>
  );
}
