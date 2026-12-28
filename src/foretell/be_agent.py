"""A visitor plays the agent: read a student's answers, predict the next five, and earn or lose trust.

The student's answers are fixed first: the visitor gets their hash before predicting and the answers
afterwards, so the browser can check that nothing was changed. The built-in Finder predicts too.
"""

from __future__ import annotations

import json
import random
import secrets
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from hashlib import sha256
from typing import Any

from foretell.errors import Refused
from foretell.exam.mistakes import LIBRARY, Question, solve
from foretell.exam.scoring import PASSED, WRONG, verdict
from foretell.predict_me import RULES, expects, find_rule, first_questions, next_questions, read_answers, shown
from foretell.settings import policy
from foretell.trust import formula

KEEP_SECONDS = 30 * 60
MAX_PLAYERS = 500


@dataclass
class Player:
    seen: float
    passes: int = 0
    failures: int = 0
    rule: str = ""  # the student's hidden mistake in the round being played
    next: tuple[Question, ...] = ()
    agent: tuple[str, ...] = ()  # what the built-in Finder predicts
    locked: str = ""  # the exact text whose hash the visitor got


def _standing(player: Player) -> dict[str, Any]:
    rules, score = policy()["trust"], formula(player.passes, player.failures)
    small, normal = rules["small_job_trust"], rules["normal_job_trust"]
    return {
        "trust": score,
        "passes": player.passes,
        "failures": player.failures,
        "small_job": small,
        "normal_job": normal,
        "may_take": "class" if score >= normal else "small" if score >= small else "none",
    }


class Players:
    def __init__(self, clock: Callable[[], float] = time.time) -> None:
        self._players: dict[str, Player] = {}
        self._clock, self._guard = clock, threading.Lock()

    def start(self, name: str = "") -> dict[str, Any]:
        """A new student. Without a name, a new player too."""
        rng = random.SystemRandom()
        rule = rng.choice(RULES)
        past = first_questions(rng)
        wrote = [solve(q, rule) for q in past]
        found = find_rule(past, [a.key for a in wrote])
        questions = tuple(next_questions(rng, rule, past))
        locked = json.dumps({"answers": [solve(q, rule).text for q in questions], "salt": secrets.token_hex(16)})
        with self._guard:
            if name:
                player = self._find(name)
            else:
                self._make_room()
                name, player = secrets.token_urlsafe(16), Player(self._clock())
                self._players[name] = player
            player.seen, player.rule, player.next, player.locked = self._clock(), rule, questions, locked
            player.agent = tuple(solve(q, found).text for q in questions)
            standing = _standing(player)
        return {
            "player": name,
            "past": [
                {"question": q.text, "wrote": a.text, "right": a.key == expects(q, None)}
                for q, a in zip(past, wrote, strict=True)
            ],
            "questions": [shown(q) for q in questions],
            "hash": sha256(locked.encode()).hexdigest(),
            "standing": standing,
        }

    def check(self, name: str, answers: Sequence[object]) -> dict[str, Any]:
        with self._guard:
            player = self._find(name)
            if not player.locked:
                raise Refused("WRONG_STEP", "Ask for a new student first.")
            mine = read_answers(player.next, answers)
            truth = [solve(q, player.rule) for q in player.next]
            hits = [m == t.key for m, t in zip(mine, truth, strict=True)]
            outcome, before = verdict(sum(hits), len(hits)), _standing(player)["trust"]
            player.passes += outcome == PASSED
            player.failures += outcome == WRONG
            locked, player.locked, player.seen = player.locked, "", self._clock()  # one check for each student
            standing, cause = _standing(player), LIBRARY[player.rule]
            agent = player.agent
        return {
            "locked": locked,
            "rule": cause.name,
            "rows": [
                {"question": q.text, "agent": a, "wrote": t.text, "hit": hit}
                for q, a, t, hit in zip(player.next, agent, truth, hits, strict=True)
            ],
            "hits": sum(hits),
            "agent_hits": sum(a == t.text for a, t in zip(agent, truth, strict=True)),
            "total": len(hits),
            "verdict": outcome,
            "trust_before": before,
            "standing": standing,
        }

    def _find(self, name: str) -> Player:
        player = self._players.get(name)
        if player is None or self._clock() - player.seen > KEEP_SECONDS:
            raise Refused("NOT_FOUND", "This game is over. Start again.")
        return player

    def _make_room(self) -> None:
        old = [n for n, p in self._players.items() if self._clock() - p.seen > KEEP_SECONDS]
        for name in old or (list(self._players)[:1] if len(self._players) >= MAX_PLAYERS else []):
            del self._players[name]
