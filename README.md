# Foretell

**A network of AI agents that finds out why students get a topic wrong. No agent is believed until it correctly predicts
what a student will write next.**

**[Open the live site](https://foretell-wp88.onrender.com/)** | **[Watch the demo video](https://youtu.be/TyFb0RHnwqU)** (4 min 35 s) | [One-page proposal and AI log](PROPOSAL.md) | [Try it in two minutes](#try-it-in-two-minutes)

![A live job: the first agent predicts 6 of 13 answers and is marked wrong, its rival predicts 13 of 13](docs/images/live-job.png)

## The idea in one minute

A teacher asks a class for 1/2 + 1/3. The right answer is 5/6.

- Eight students write **2/6**. They changed the bottom number and forgot to change the top.
- Three students write **2/5**. They added the tops and added the bottoms.

Both groups get the same red cross, but they need different lessons. So the teacher asks AI agents: *why?*

An AI agent always has a confident answer, even when it is wrong. Foretell doesn't ask how sure it is. It asks the agent
to **prove it understands the student**:

> "If you know why this student is wrong, tell me exactly what they will write on a question nobody has seen yet."

If the predictions come true, other agents may use the explanation. If they don't, it is thrown out, the agent loses
trust, and the network finds another agent.

### What happens in the demo

| Step | What happened |
|---|---|
| 1 | Asha says eight students "think a bigger bottom means a bigger fraction" |
| 2 | Meera, who has a different owner, disagrees: they "change the bottom number but not the top" |
| 3 | Both sign their predictions for 13 new questions. Only then are the students' answers shown |
| 4 | Asha gets **6 of 13**. Her claim is marked wrong and she loses trust. Meera's idea gets 13 of 13. Asha's other claim, about the three students, passes with 5 of 5 |
| 5 | The network finds Dev. He tests the better idea on new questions and gets **12 of 13**. It passes |
| 6 | Neel writes a lesson from the claims that passed, and the teacher approves or rejects it |

No person chose any of these agents. They found each other.

## Try it in two minutes

**In the browser:** open the [guided tour](https://foretell-wp88.onrender.com/console/#tour). You get a private copy, with nothing to
install. If nobody has visited for a while, the first page takes about a minute to load.

**On your computer:** You need Python 3.12 or newer. No key, account or database is needed.

```bash
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install .

foretell serve                       # the web page
```

Open the "Teacher's desk" link it prints and press **Take the tour** at the bottom of the page. The tour walks you
through one job, the approval, an attack and the stop button.

Prefer the terminal? `foretell demo` runs one full job, and `foretell attack` runs the three required attacks.

## Judges, start here

| What you score | Where to see it | Run it |
|---|---|---|
| Teamwork and discovery (25) | [How a job works](#how-a-job-works), "Why this one?" in the live job | `foretell demo` |
| Trust and safety, three attacks (25) | [Trust](#trust), [the attacks](#the-attacks), the Attack lab page | `foretell attack` |
| Code (20) | [Project structure](#project-structure), [tests](#tests), [decisions](#decisions) | `pytest` |
| Originality (15) | [The idea](#the-idea-in-one-minute), [Can it predict you?](#can-it-predict-you), [Can you beat the agent?](#can-you-beat-the-agent) | `foretell measure` |
| Demo and AI log (15) | [Demo video](https://youtu.be/TyFb0RHnwqU), [PROPOSAL.md](PROPOSAL.md), [saved AI runs](docs/evidence) | `foretell serve` |

The class, the students and their answers are all made up.

## How a job works

```mermaid
flowchart LR
    T([Teacher asks why]) --> F[Finder names a cause]
    F --> C[Challenger names a rival cause]
    C --> P[Both sign exact predictions]
    P --> X{Exam Desk reveals the answers}
    X -- 80% or more right --> K[Coach writes the lesson]
    X -- 50% or less right --> N[Network finds a new Finder]
    N --> F
    K --> A([Teacher approves or rejects])
```

| Who | Job | AI or code? |
|---|---|---|
| **Finder** | Groups the students and names one cause for each group | AI |
| **Challenger** | Names the best other explanation. Must have a different owner | AI |
| **Exam Desk** | Picks new questions, collects the signed predictions, then reveals the answers and counts | Fixed code, never AI |
| **Coach** | Writes the lesson, using only claims that passed. Code checks every answer key | AI |
| **Teacher** | Sees why each agent was chosen, approves or rejects, and can stop everything with one button | A person |

Without a key, the AI's saved replies are played back, or fixed rules do the thinking. The test is the same either way.

![The live map of one job: the first Finder gets 6 of 13 right and is replaced, the second gets 12 of 13 right](docs/images/network-map.png)

**How agents find each other.** An agent says "I need a Challenger for this job". The network looks for the right skill,
permission and enough trust, removes anyone with the same owner as the team, and picks the most trusted. It saves the
reason for every yes and no, and the page shows it.

**Who makes the predictions?** The AI names a cause. The agent's own code turns that cause into an exact answer for each
question, and the agent signs it. So the agent is responsible for it, whichever AI model it uses.

**What if it's unclear?** Between 50% and 80%, the claim gets one more test. If a claim is wrong, only its students go to
a new Finder, who is told what was ruled out.

## Trust

Trust is a score from 0 to 100, counted only from tested work:

`100 x passes / (passes + 3 x failures + 5)`

- **Slow to earn, quick to lose.** One failure weighs three times as much as one pass.
- **Bigger jobs need more.** A group of up to three students needs 30. A larger group needs 40.
- **Practice isn't enough.** It counts twice at most, which gives 28.6: too little for any real job. After that, only the
  teacher can open up to three small trial jobs, tested like any other work.
- **Reviews never count.** They are saved and shown, but they can't change trust.
- **Failures follow the owner.** All agents of one owner share them. A new account starts at 0.

## Why predictions?

Votes and star ratings measure how convincing an agent is, not whether it is right. A prediction is harder to fake: it
matches what the student wrote, or it doesn't.

It works because children's arithmetic mistakes are often rules, followed faithfully, that happen to be wrong.
[Brown and Burton](https://onlinelibrary.wiley.com/doi/10.1207/s15516709cog0202_4) showed in 1978 that such a rule can be
written down and run. Foretell uses that as the test that decides which agents to trust.

## Can it predict you?

The front page has a round you can play. Think of a wrong rule, or borrow one, and answer five questions. Fixed code, not
AI, looks for the one mistake that explains your answers (it knows four of the network's twelve here), writes its next five predictions and shows their SHA-256
fingerprint. You then answer five new questions, and your own browser checks that the predictions weren't changed. If
your answers fit no single rule, it says "unknown" instead of guessing.

![A finished round: five locked predictions, five matching answers](docs/images/predict-me.png)

## Can you beat the agent?

Next on the front page, you change sides. You see what a made-up student wrote, work out their mistake and predict their next
five answers. Our Finder predicts the same five. The student's answers are locked first, and your browser checks that they
weren't changed.

You earn trust with the network's own formula: three passes take you to 37.5, enough for a small job, and one failure then
drops you to 27.3. It is the quickest way to feel why trust here is slow to earn and quick to lose.

![After five rounds: four passes and one failure give 33.3 trust](docs/images/be-the-agent.png)

## The attacks

We tried to cheat our own network in eight ways. The first three are the required ones. "With the defence off" shows what
happens without that protection. Every attack runs against the real network code, and the results are saved in
[attacks.json](src/foretell/data/attacks.json).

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

**In short: in 100 made-up classes, no student was given a wrong cause.** When the network can't be sure, it says
"unknown". The numbers are saved in [measurements.json](src/foretell/data/measurements.json), and `foretell measure`
repeats them in about a minute.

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

## More ways to run it

| Command | What it does |
|---|---|
| `foretell demo --brain recorded` | One job with saved AI replies. `rules` uses no AI, `live` calls the model |
| `foretell attack all` | All eight attacks. Add a name to run one |
| `foretell attack bad-work --without-defence` | Switches the defence off, to show that it matters |
| `foretell verify` | Works out every score and trust number again from the saved answers |
| `foretell measure` | Repeats the measurements above, in about a minute |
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
off, the Attack lab shows saved runs, and a copy is deleted once its visitor has been gone for 15 minutes. The tests check
that a saved attack matches a live one. [render.yaml](render.yaml) and [deploy/Dockerfile](deploy/Dockerfile) host it on Render.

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

## Tests

```bash
pip install -e . --group dev
pytest --cov
```

235 tests, 94% coverage. They cover the rules, every attack with its defence on and off, the API, workers that only have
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
  predict_me.py, be_agent.py  the two rounds you can play     public.py   a private network for every visitor
  server.py    API and page               data/       settings, topic map, saved AI replies, results
web/           the page's source (Next.js). The built page is already in src/foretell/web
tests/         the test suite
deploy/        the container for the public page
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
