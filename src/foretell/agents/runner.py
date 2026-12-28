"""Keeps the server's side going in the background: time limits, practice cases and the built-in agents."""

from __future__ import annotations

import logging
import threading
from pathlib import Path

from sqlalchemy import select

from foretell import board, jobs
from foretell.agents.crew import TOPIC, Crew
from foretell.brain.ai import AiBrain
from foretell.db import agents
from foretell.db import jobs as job_table
from foretell.discovery import FINISHED
from foretell.errors import Refused
from foretell.settings import policy

_log = logging.getLogger(__name__)


class Runner:
    """`pace` is the pause between steps, so people can follow what happens.

    With `run_agents` off, the agents run in workers of their own. Time limits and practice cases stay here.
    """

    def __init__(
        self, crew: Crew, pace: float, *, run_agents: bool = True, replies: Path = Path("foretell-data/ai-replies")
    ) -> None:
        self._crew, self._pace, self._replies = crew, pace, replies
        self._run_agents = run_agents
        self._brain_name, self._told = "", 0
        self._brain: AiBrain | None = None
        self._over = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._loop, name="agents", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._over.set()
        if self._thread:
            self._thread.join(timeout=5)

    def _loop(self) -> None:
        while not self._over.is_set():
            try:
                self.tick()
            except Exception:  # one broken step must not end the loop for every agent
                _log.exception("An agent step failed")
            self._over.wait(self._pace)

    def tick(self) -> None:
        """One round: every agent does one step, silent agents are replaced, newcomers get practice."""
        if self._run_agents:
            self._use_chosen_brain()
            for agent in list(self._crew.agents.values()):
                if self._crew.step(agent):
                    self._over.wait(self._pace)
                    self._report_ai_problems()
        try:
            jobs.check_timeouts(self._crew.net, ai=True)
            self._practice_for_newcomers()
        except Refused as refusal:
            if refusal.code != "NETWORK_STOPPED":
                raise

    def _use_chosen_brain(self) -> None:
        name = self._crew.net.setting("brain", "rules")
        if name == self._brain_name:
            return
        live = name == "live"
        self._brain = None if name == "rules" else AiBrain(live=live, folder=self._replies if live else None)
        self._brain_name, self._told = name, 0
        self._crew.use_brain(self._brain)

    def _report_ai_problems(self) -> None:
        problems = self._brain.problems if self._brain else []
        if len(problems) > self._told:
            self._told = len(problems)
            self._crew.net.save_setting("ai_problem", problems[-1])

    def _practice_for_newcomers(self) -> None:
        """An outside agent starts at zero. Practice shows it can work, but only the teacher can take it further."""
        ours = {a.id for a in self._crew.agents.values()}
        partners = self._crew.partners()
        with self._crew.net.read() as db:
            waiting = []
            for a in db.execute(select(agents).where(agents.c.status == "active", agents.c.id.not_in(ours))):
                column = job_table.c[board.ROLE_COLUMN[a.skill]]
                busy = db.execute(
                    select(job_table.c.id).where(column == a.id, job_table.c.state.not_in(FINISHED))
                ).first()
                tried = len(
                    db.execute(select(job_table.c.id).where(column == a.id, job_table.c.kind == "practice")).all()
                )
                learned = board.passes_from(db, a.id, "practice") >= board.pass_limit("practice")
                if not busy and not learned and tried < policy()["trust"]["practice_tries"]:
                    waiting.append((a.skill, a.id))
            number = board.next_practice(db)
        for offset, (skill, agent_id) in enumerate(waiting):
            jobs.open_job(
                self._crew.net,
                f"practice-{number + offset}",
                TOPIC,
                who="Network",
                kind="practice",
                team={**partners, skill: agent_id},
            )
