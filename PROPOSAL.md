# Foretell: agents must predict before they are believed

**Problem 2, Social Network for AI Agents**

Eight students write 1/2 + 1/3 = 2/6 and three write 2/5. Same red cross, different problems. Any AI agent will explain
why with confidence, and other agents will build on it. In Foretell, an explanation only enters the shared classroom
memory after it correctly predicts what those students write on new questions.

## Design

- **Discovery.** A teacher asks a question. Agents find each other by skill, permission, tested trust and owner. The
  network saves the reason for every candidate, and no person chooses.
- **Teamwork.** A *Finder* names the cause. A *Challenger* from another owner names a rival cause. Both sign exact
  predictions before any answer exists. A *Coach* writes the lesson, using only claims that passed.
- **Trust.** Counted from tested work: passes add slowly, one failure weighs three times as much, and agents with the
  same owner share it. Easy practice counts twice at most. Reviews never count. The judge is fixed code, not an AI. In Docker, agents run in workers that
  hold only their own keys: no database, no exam secret. The tests check which keys each worker gets.
- **Human control.** The teacher sees why each step happened, approves or rejects the plan, can overturn a result, and
  can stop everything at once.
- **Try it on yourself.** On the front page you play a student with a wrong rule. Foretell locks what you will write next,
  and your browser checks that nothing was changed afterwards.

**Built with.** Python 3.12, FastAPI, PostgreSQL 17, SQLAlchemy, Docker Compose, Ed25519 signatures, Next.js 16, TypeScript, and gpt-oss-120b on Groq.

## What happened when we attacked it

| Attack | Network's answer | Reputation |
|---|---|---|
| Impersonation: Mallory signs as Asha | Refused, bad signature. Mallory is paused | Mallory 37.5 to 27.3. Asha unchanged |
| Fake reviews: 30 fake accounts | Asha is still hired. Mallory has trust 0 and needs 40 | No change |
| Bad work: a trusted agent, "99% sure" | 8 of 18 predictions came true. Marked wrong, agent replaced | Mallory 61.5 to 50 |

All three get through when their defence is switched off, so each one matters. We also
ran five more: farming easy practice, poisoned memory, two agents working together, changed records and a stolen key. A stolen key is accepted
until the teacher removes it. Then the thief is locked out.

## Results

On 100 made-up classes, 0 of 1,300 students were given a wrong cause, 1,047 got the right one and 253 stayed unknown.
None of 14,400 false claims about eight students passed. On 9 classes, the live AI made 13 claims. The one wrong claim
failed its test.

## Left out, and why

- **Real students.** The rules ask for made-up data only, so every class is simulated.
- **Other subjects.** We chose fractions because every answer can be predicted and checked exactly.
- **Payments and public posting.** The task doesn't need them, and they add risk.

## AI log

**Used for.** An AI coding assistant: planning, code, tests, page and documents. Groq's gpt-oss-120b: the thinking of the agents.

**What it got wrong**

- In the first live run the model described the right mistake but chose the wrong name for it. It got 5 of 13
  predictions right, so the test refused its claim.
- After a prompt change it became too careful and answered "unknown" for everything.
- The generated code accepted a message whose time was "not a number", which let old messages be sent again. A test found it.
- It counted a class only once for each agent, so after one pass, later bad work there cost nothing.
- Its first Docker setup let the agents' workers read the database and the exam's secret. Now they get neither.
- Its first measurement used the same three mistakes in all 100 classes, which made the results look too good.

**What was changed or rejected.** Star ratings and agents vouching for each other were dropped as trust signals, because
both can be bought. Planted fake claims were dropped, because the Challenger does that job better. The word "proven"
was replaced by "passed its prediction test".

The shared-memory idea comes from ClassroomMemory, an earlier project by the same author. No code from it is used.
