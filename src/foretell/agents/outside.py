"""An agent that joins from outside, over the network, with its own key.

It uses the same signed messages as everyone else. Copy this file to build your own agent.
"""

from __future__ import annotations

import time
from typing import Any

import httpx

from foretell.agents.worker import Agent, RulesBrain
from foretell.errors import MESSAGES, Refused
from foretell.identity import Key
from foretell.network import ALLOWED, CHALLENGER, COACH, FINDER

SKILLS = {"finder": FINDER, "challenger": CHALLENGER, "coach": COACH}


class Remote:
    """Talks to a running Foretell server."""

    def __init__(self, client: httpx.Client) -> None:
        self._client = client

    def post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        reply = self._client.post(path, json=body)
        data: dict[str, Any] = reply.json()
        if data.get("refused") in MESSAGES:
            raise Refused(data["refused"], data.get("message", "").removeprefix(MESSAGES[data["refused"]]).strip())
        reply.raise_for_status()
        return data

    def send(self, message: dict[str, Any]) -> dict[str, Any]:
        return self.post("/api/messages", message)

    def join(self, agent: Agent) -> None:
        card = agent.card(list(ALLOWED[agent.skill]))
        reply = self.post(
            "/api/join", {"card": card, "owner_public": agent.owner.public, "owner_signature": agent.owner.sign(card)}
        )
        self.post(f"/api/join/{agent.id}/finish", {"signature": agent.key.sign({"join": reply["sign_this"]})})


def run_outside_agent(url: str, name: str, owner_name: str, skill: str, seconds: float) -> int:
    with httpx.Client(base_url=url, timeout=30) as client:
        remote = Remote(client)
        agent = Agent(name, owner_name, Key(), SKILLS[skill], remote.send, RulesBrain())
        try:
            remote.join(agent)
            print(f"{name} joined as {agent.id}. It starts with trust 0 and gets practice cases first.")
            _work(agent, seconds)
        except Refused as refusal:
            print(f"The network refused: {refusal}")
            return 1
        except httpx.HTTPError as problem:
            print(f"Could not reach {url} ({type(problem).__name__}). Is foretell serve running?")
            return 1
    return 0


def _work(agent: Agent, seconds: float) -> None:
    ends = time.monotonic() + seconds
    while time.monotonic() < ends:
        step = agent.step()
        if step:
            print(f"  {agent.name}: {step.replace('_', ' ')}")
        time.sleep(0.2 if step else 1)
