"""Sets up the demo network: made-up owners, their agents and warm-up jobs that really run."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from sqlalchemy import select

from foretell import board, jobs
from foretell.agents.worker import Agent, Brain, RulesBrain
from foretell.board import ROLE_COLUMN
from foretell.db import agents as agent_table
from foretell.db import jobs as job_table
from foretell.discovery import FINISHED
from foretell.errors import Refused
from foretell.exam.desk import ExamDesk
from foretell.identity import Key
from foretell.network import ALLOWED, CHALLENGER, COACH, FINDER, Network

CAST = (
    ("Asha", "Northside Labs", FINDER),
    ("Dev", "Bluebird AI", FINDER),
    ("Ravi", "Openfield", CHALLENGER),
    ("Meera", "Riverbank", CHALLENGER),
    ("Echo", "Northside Labs", CHALLENGER),
    ("Tara", "Lantern", COACH),
    ("Neel", "Kite Studio", COACH),
    ("NewBot", "Fresh Start", CHALLENGER),
)
PRACTICE_TEAMS = (("Asha", "Ravi", "Tara"), ("Dev", "Meera", "Neel"))
TOPIC = "add_unlike"


@dataclass
class Crew:
    net: Network
    seed: str
    agents: dict[str, Agent] = field(default_factory=dict)

    def make(self, name: str, owner_name: str, skill: str, *, key: Key | None = None) -> Agent:
        return Agent(
            name,
            owner_name,
            Key.from_seed(f"{self.seed}|owner|{owner_name}"),
            skill,
            self.net.handle,
            RulesBrain(),
            key or Key.from_seed(f"{self.seed}|agent|{name}|{owner_name}|{skill}"),
            clock=self.now,
        )

    def add(self, name: str, owner_name: str, skill: str, *, key: Key | None = None, max_group: int = 40) -> Agent:
        """Joins an agent the same way an outside agent would."""
        agent = self.make(name, owner_name, skill, key=key)
        card = agent.card(list(ALLOWED[skill]), max_group)
        reply = self.net.join(card, agent.owner.public, agent.owner.sign(card))
        self.net.finish_joining(agent.id, agent.key.sign({"join": reply["sign_this"]}))
        self.agents[name] = agent
        return agent

    def use_brain(self, brain: Brain | None) -> None:
        for agent in self.agents.values():
            agent.brain = brain or RulesBrain()

    def now(self) -> float:
        with self.net.read() as db:
            return self.net._now(db)

    def partners(self) -> dict[str, str]:
        """Built-in agents that work beside a newcomer."""
        return {skill: self.agents[name].id for skill, name in zip(ROLE_COLUMN, PRACTICE_TEAMS[1], strict=True)}

    def build_record(self, finder: str, challenger: str, coach: str, times: int) -> None:
        """Practice first, then trial jobs that the teacher opens. There is no other way to earn starting trust."""
        team = {FINDER: self.agents[finder].id, CHALLENGER: self.agents[challenger].id, COACH: self.agents[coach].id}
        for _ in range(times):
            with self.net.read() as db:
                number = board.next_practice(db)
                new = board.can_still_learn(db, team.values(), "practice")
            kind = "practice" if new else "trial"
            self.run(jobs.open_job(self.net, f"practice-{number}", TOPIC, kind=kind, team=team))

    def open_trial(self, agent_id: str) -> int:
        """The teacher lets a newcomer try a small job. Its work is tested like any other."""
        with self.net.read() as db:
            row = db.execute(select(agent_table).where(agent_table.c.id == agent_id)).first()
            if row is None:
                raise Refused("UNKNOWN_AGENT")
            problem = board.trial_problem(db, row)
            number = board.next_practice(db)
        if problem:
            raise Refused("NOT_ALLOWED", problem)
        team = {**self.partners(), row.skill: agent_id}
        return jobs.open_job(self.net, f"practice-{number}", TOPIC, kind="trial", team=team)

    def run(
        self, job_id: int, *, max_steps: int = 80, watch: Callable[[str, str], None] | None = None, until: str = ""
    ) -> str:
        """Lets every agent work until the job needs a person, is finished or reaches `until`."""
        for _ in range(max_steps):
            busy = False
            for name, agent in self.agents.items():
                step = self.step(agent)
                if step:
                    busy = True
                    if until and self.state(job_id) == until:
                        return until
                    if watch:
                        watch(name, step)
            state = self.state(job_id)
            if state in FINISHED or not busy:
                return state
        return self.state(job_id)

    @staticmethod
    def step(agent: Agent) -> str | None:
        """An agent that may not work right now simply waits, like a real one would."""
        try:
            return agent.step()
        except Refused as refusal:
            if refusal.code in ("PAUSED", "REMOVED", "NETWORK_STOPPED"):
                return None
            raise

    def state(self, job_id: int) -> str:
        with self.net.read() as db:
            return str(db.execute(select(job_table.c.state).where(job_table.c.id == job_id)).scalar_one())


def build(
    url: str = "sqlite://",
    *,
    seed: str = "demo",
    net: Network | None = None,
    brain: Brain | None = None,
    warm_up: bool = True,
) -> Crew:
    """A ready network. Without `net` it lives in memory and the seed makes every run repeatable."""
    if net is None:
        net = Network(url, desk=ExamDesk(f"desk|{seed}"), key=Key.from_seed(f"{seed}|network"))
    crew = Crew(net, seed)
    for name, owner, skill in CAST:
        crew.add(name, owner, skill)
    if warm_up:
        for team in PRACTICE_TEAMS:
            crew.build_record(*team, times=5)
        crew.run(jobs.open_job(crew.net, "class-1", TOPIC))
    if brain:
        crew.use_brain(brain)
    return crew


def reopen(net: Network, seed: str) -> Crew:
    """The built-in agents of a saved network. They already joined, so they only need their keys back."""
    crew = Crew(net, seed)
    for name, owner, skill in CAST:
        crew.agents[name] = crew.make(name, owner, skill)
    return crew
