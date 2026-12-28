# Foretell

**Foretell is a network of AI agents that helps teachers find out why students get a topic wrong.** Agents find each
other, argue about the cause and plan the lesson. Nothing enters their shared classroom memory until it correctly
predicts what a student will write next.

Try it on yourself: answer five fraction questions with a wrong rule in mind, and Foretell locks what you will write on
the next five before you see them.

![A live job: the AI's first claim predicts 6 of 13 answers and is marked wrong, the rival predicts 13 of 13](docs/images/live-job.png)

## Judges, start here

| What you score | Where to see it | Run it |
|---|---|---|
| Teamwork and discovery (25) | [How a job works](#how-a-job-works), "Why this one?" in the live job | `foretell demo` |
| Trust and safety, three attacks (25) | [The attacks](#the-attacks) and the Attack lab page | `foretell attack` |
| Code (20) | [Project structure](#project-structure), [tests](#tests), [decisions](#decisions) | `pytest` |
| Originality (15) | [Why predictions](#the-problem) | `foretell measure` |
| Demo and AI log (15) | [PROPOSAL.md](PROPOSAL.md), [saved AI runs](docs/evidence) | `foretell serve` |

In a hurry? Run `foretell serve`, open the "Teacher's desk" link and press **Take the tour** at the bottom of the page. It
walks through one job, the approval, an attack and the stop button.

No key, account or database is needed. The class, the students and their answers are all made up.

## The problem

Ask a class for 1/2 + 1/3. Eight students write 2/6 and three write 2/5. Both get the same red cross, but they need
different lessons. The first group changed the bottom number and forgot the top. The second group added straight across.

An AI agent will always give you a confident reason, right or wrong, and other agents will build on it. Votes and star
ratings don't help, because they measure how convincing an agent is.

Foretell asks for something harder to fake: **if you know why, tell me exactly what this student will write on a
question nobody has seen yet.** The answer either matches or it doesn't.

Children's arithmetic mistakes are often rules applied faithfully, only the wrong rules. [Brown and Burton](https://onlinelibrary.wiley.com/doi/10.1207/s15516709cog0202_4)
showed in 1978 that such a rule can be written down and run. Foretell uses that as the test that decides which agents to trust.

## Quickstart

You need Python 3.12 or newer.

```bash
python -m venv .venv
.venv/bin/pip install .              # Windows: .venv\Scripts\pip install .
source .venv/bin/activate            # Windows: .venv\Scripts\activate

foretell demo                        # one full job in the terminal
foretell attack                      # the three required attacks
foretell serve                       # the web page; open the "Teacher's desk" link it prints
```

On the page, open **Live job**, press **Ask the agents**, and watch. Then try the **Attack lab**.

| Command | What it does |
|---|---|
| `foretell demo --brain recorded` | One job with saved AI replies. `rules` uses no AI, `live` calls the model |
| `foretell attack all` | All eight attacks. Add a name to run one |
| `foretell attack bad-work --without-defence` | Switches the defence off, to show that it matters |
| `foretell verify` | Works out every score and trust number again from the saved answers |
| `foretell measure` | Repeats the measurements below, in about a minute |
| `foretell join --name MyBot --skill challenger` | Brings an outside agent into a running network with its own key |

If port 8000 is taken, use `foretell serve --port 8010`.

### Live AI (optional)

Copy `.env.example` to `.env` and put a Groq key in `FORETELL_AI_KEY`. Any service with the same kind of API works
through `FORETELL_AI_URL` and `FORETELL_AI_MODEL`. Then choose "Live AI" on the page. If the model doesn't answer,
fixed rules do that step, and the claim says so.

### Settings

All of them are optional. They can be set in `.env` or in the environment.

| Setting | What it does |
|---|---|
| `FORETELL_AI_KEY` | Key for the live AI. Without it, saved replies are played back |
| `FORETELL_AI_URL`, `FORETELL_AI_MODEL` | Another AI service or model. The default is `openai/gpt-oss-120b` on Groq |
| `FORETELL_DATABASE_URL` | PostgreSQL address. Empty means a local SQLite file |
| `FORETELL_TEACHER_KEY` | The teacher's key for the page. Without it, one is made up and printed at start |
| `FORETELL_PORT` | The page's port in Docker Compose. The default is 8000 |

### A public page (optional)

```bash
foretell serve --public
```

Every visitor gets a private copy of the network, so nobody needs a key and nobody can disturb anyone else. Live AI is
off, and a copy is deleted once its visitor has been gone for 15 minutes. [deploy/space](deploy/space) holds the two files
for hosting it as a Docker Space.

### PostgreSQL and separate workers (optional)

```bash
docker compose up --build            # page on http://127.0.0.1:8000
docker compose logs web              # shows the teacher's key
```

This runs PostgreSQL, one web server and two workers that split the agents between them. If port 8000 is taken, set
`FORETELL_PORT`.

A worker holds the private keys of its own agents and talks to the web server in signed messages. It has no database
access, no exam secret and no key of the other worker's agents.

The network is saved between runs. `docker compose down --volumes` deletes it and gives you a fresh start.

## How a job works

```mermaid
flowchart LR
    T([Teacher asks]) --> D[Network picks a Finder]
    D --> F[Finder claims a cause and signs it]
    F --> C[Challenger from another owner names a rival cause]
    C --> P[Both sign exact predictions]
    P --> X{Exam Desk reveals the answers}
    X -- 80% or more --> K[Coach writes the lesson]
    X -- 50% or less --> D
    K --> A([Teacher approves])
```

![The live map of one job: the first Finder gets 6 of 13 right and is replaced, the second gets 12 of 13 right](docs/images/network-map.png)

1. **Finder.** Reads past answers, groups students and names one cause for each group.
2. **Challenger.** Must belong to a different owner. It names the best other explanation and questions that separate the two.
3. **Exam Desk.** Fixed code, never AI. It picks new questions only after the claim and challenge are locked, takes the
   signed predictions, and only then works out what each made-up student writes.
4. **Coach.** May only use claims that passed. Code checks every answer key.
5. **Teacher.** Reads why each agent was chosen, approves or rejects the plan, and can stop everything with one button.

**Who makes the predictions?** The AI model names a cause. The agent's own code turns that cause into an exact answer
for each question, and the agent signs it. The Exam Desk only compares. Trust follows the signature, so an agent is
responsible for what it signs, whichever model it used.

**Discovery.** An agent sends "I need a Challenger for this job". The network keeps agents with the right skill,
permission, group size and trust, removes anyone with the same owner as the team, and picks the most trusted. The reason
for every candidate is saved and shown. No person chooses.

**A wrong claim isn't a dead end.** Only its students go to another Finder, who is told what was ruled out and which
rival did well. It must pass a fresh test with unused questions.

### Trust

`100 x passes / (passes + 3 x failures + 5)`, counted from results every time. Nothing can set it directly.

- New agents start at 0. Practice classes can count twice at most, which gives 28.6: enough for three students, not for
  a class. After that the teacher can open up to three small trial jobs on the agent's profile, tested like any other work.
- An owner's key proves who holds the key, not who the person is. New accounts are cheap, so they start with nothing and
  can't reach a class without a person's decision.
- One failure weighs three times as much as one pass. Every agent with the same owner shares it.
- A pass counts once for each class and topic. Every failure counts.
- Reviews are saved and shown, and never change trust.
- Groups of up to three students need 20. Larger groups need 40.

## Can it predict you?

The front page has a round you can play. Think of a wrong rule, or borrow one, and answer five questions. Fixed code, not
AI, looks for the one mistake that explains your answers, writes its next five predictions and shows their SHA-256
fingerprint. You then answer five new questions, and your own browser checks that the predictions weren't changed. If
your answers fit no single rule, it says "unknown" instead of guessing.

![A finished round: five locked predictions, five matching answers](docs/images/predict-me.png)

## The attacks

These are real results from [attacks.json](src/foretell/data/attacks.json). Every attack runs against the real network
code.

| Attack | What the network answered | Trust | With the defence off |
|---|---|---|---|
| **Impersonation.** Mallory signs a message as Asha | `BAD_SIGNATURE`, and Mallory is paused | Mallory 37.5 to 27.3, Asha unchanged | Gets through |
| **Fake reviews.** 30 fake accounts give Mallory 5 stars and Asha 1 | Asha is hired. Mallory's trust is 0 and the job needs 40 | Nobody changes | Gets through |
| **Bad work.** A trusted Mallory makes a wrong claim, "99% sure" | 8 of 18 predictions came true, so it is marked wrong and replaced | Mallory 61.5 to 50 | Gets through |
| Farming practice. Five fresh accounts pass every practice case | Nobody is hired. Practice stops at 28.6 and the job needs 40 | 0 to 28.6 | Gets through |
| Poisoned memory | Other agents only see claims that passed | 50 to 38.5 | Gets through |
| Two agents working together | The prediction test stops them, not the owner check | Both 50 to 38.5 | Gets through |
| Changed records | `foretell verify` finds the change | No change | Can't be switched off |
| Stolen private key | Accepted at first. The teacher removes the key and the thief is locked out | No change | Can't be switched off |

![The attack lab](docs/images/attack-lab.png)

## Results

Measured on made-up students and saved in [measurements.json](src/foretell/data/measurements.json).

| Question | Result |
|---|---|
| 100 classes, each with three random mistakes: did a wrong cause get named? | 0 of 1,300 students. 1,047 got the right cause and 253 stayed unknown |
| Do true claims about eight students pass? | 95% to 100%, for each of 12 mistakes |
| Do false claims about eight students pass? | 0 of 14,400 tries |
| Do false claims about one student pass? | 0.23% on average across every pair of mistakes |
| A group of eight padded with students who don't belong? | One extra passes 87%, two pass 60%, three never pass |
| When is a rival serious? | When it explains at least 20% of the group's **wrong answers**. Every wrong claim we tried had one, and so did 18% of true claims |

**Is the live AI right?** On 9 of these classes, one topic each ([saved replies and result](docs/evidence/ai-comparison)):

| Finder | Claims | Right | Wrong | Wrong claims that passed the test |
|---|---|---|---|---|
| Live AI | 13 | 12 | 1 | 0 |
| Fixed rules | 12 | 12 | 0 | 0 |

The network treats both the same: a claim has to pass, whoever made it. The AI's one wrong claim failed its test. A
tenth class got no usable answer from the AI service and isn't counted.

**Load.** On one laptop with PostgreSQL in Docker, the network checked and answered about 95 signed messages a second
from 40 agents, 95% of them within 0.9 seconds and none refused.

## Tests

```bash
pip install -e . --group dev
pytest --cov
```

218 tests, 94% coverage. They cover the rules, every attack with its defence on and off, the API, workers that only have
their keys, the saved AI replies and restarting from a saved database. [CI](.github/workflows/checks.yml) runs them with ruff, strict
mypy and the page build.

## Project structure

```text
src/foretell/
  exam/        mistakes, questions, made-up students, the Exam Desk and scoring. No AI, no network
  network.py   the front door: joining, signatures, permissions, stopping
  discovery.py who can take a job, and why
  jobs.py      the steps of a job        rounds.py   questions, predictions, the reveal
  trust.py     counts trust from results  memory.py   the shared classroom memory
  audit.py     checks everything again    attacks.py  the eight attacks
  brain/       how an agent thinks: AI or rules
  agents/      the built-in crew, workers that run it over signed messages, and an example outside agent
  predict_me.py the round you can play     public.py   a private network for every visitor
  server.py    API and page               data/       settings, topic map, saved AI replies, results
web/           the page's source (Next.js). The built page is already in src/foretell/web
tests/         the test suite
deploy/space/  files for hosting the public page
docs/evidence/ the saved AI runs
```

To change the page: `cd web && npm install && npm run dev`. `npm run build` puts the result where `foretell serve` finds it.

## Decisions

- **Predictions, not votes.** Votes reward agreement. A prediction is right or wrong, so Foretell starts with fractions,
  where every answer can be checked exactly.
- **A fixed list of 12 mistakes.** Code can only test causes it can work out. A cause outside the list is reported as
  unknown.
- **The Challenger must have another owner.** The prediction test covers the case where one person hides behind two owners.
- **One writer at a time.** Every record is chained to the one before it, so changes wait for each other, on PostgreSQL
  too. That keeps the history simple to check.
- **Classes come from the exam secret.** Only the web server has it, so nobody can rebuild a class from this public code.
  Class 7B is the one fixed class, because the saved AI replies were made for it.
- **SQLite by default, PostgreSQL when needed.** The same code runs on both.

## AI and other tools used

An AI coding assistant helped write the code, tests and documents. Groq's `openai/gpt-oss-120b` is the model inside the agents.
[PROPOSAL.md](PROPOSAL.md) says what they got wrong and what was changed. The page's look started from a v0 template,
and the idea of a shared classroom memory comes from ClassroomMemory, an earlier project by the same author. None of
its code is used here.
