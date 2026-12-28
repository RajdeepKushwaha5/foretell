"""Runs agents in a process of their own. All it has is their private keys and the network's address.

It can't open the database, read the exam's secret or see another worker's keys. Everything goes through
signed messages, exactly like an agent that joined from outside.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import httpx

from foretell.agents.crew import Crew
from foretell.agents.outside import Remote
from foretell.agents.worker import Agent, RulesBrain
from foretell.brain.ai import AiBrain
from foretell.identity import Key

_log = logging.getLogger(__name__)
RETRY_SECONDS = 2


def hand_out_keys(agents: Iterable[Agent], folder: Path) -> None:
    """Writes one key file for each agent, for the one worker that runs them."""
    folder.mkdir(parents=True, exist_ok=True)
    for agent in agents:
        file = folder / f"{agent.name}.json"
        file.touch(mode=0o600)
        given = {"name": agent.name, "owner": agent.owner_name, "skill": agent.skill, "private": agent.key.private_hex}
        file.write_text(json.dumps(given), encoding="utf-8")


class RemoteCrew:
    def __init__(self, client: httpx.Client, keys: Path, pace: float, replies: Path) -> None:
        files = sorted(keys.glob("*.json"))
        if not files:
            raise ValueError(f"No agent keys in {keys}. Start the server with: foretell serve --hand-out {keys} Asha")
        self._client, self._pace, self._replies = client, pace, replies
        self._clock_ahead, self._brain_name = 0.0, "rules"
        self._over = threading.Event()
        send = Remote(client).send
        self.agents = [self._agent(json.loads(f.read_text(encoding="utf-8")), send) for f in files]

    def _agent(self, given: dict[str, str], send: Any) -> Agent:
        # The owner's key is only needed to join, and the server did that. The worker never gets it.
        return Agent(
            given["name"],
            given["owner"],
            Key(),
            given["skill"],
            send,
            RulesBrain(),
            Key(bytes.fromhex(given["private"])),
            clock=lambda: time.time() + self._clock_ahead,
        )

    def run(self) -> None:
        while not self._over.is_set():
            try:
                self.tick()
            except httpx.HTTPError as problem:
                _log.warning("The network didn't answer (%s). Trying again", type(problem).__name__)
                self._over.wait(RETRY_SECONDS)
            except Exception:  # one broken step must not end the loop for every agent
                _log.exception("An agent step failed")
            self._over.wait(self._pace)

    def stop(self) -> None:
        self._over.set()

    def tick(self) -> None:
        """One round: follow the teacher's settings, then every agent does one step."""
        self._follow_settings()
        for agent in self.agents:
            if Crew.step(agent):
                self._over.wait(self._pace)

    def _follow_settings(self) -> None:
        reply = self._client.get("/api/health")
        reply.raise_for_status()
        settings = reply.json()
        self._clock_ahead = settings["time"] - time.time()
        if settings["brain"] == self._brain_name:
            return
        self._brain_name = settings["brain"]
        live = self._brain_name == "live"
        brain = AiBrain(live=live, folder=self._replies if live else None) if self._brain_name != "rules" else None
        for agent in self.agents:
            agent.brain = brain or RulesBrain()
