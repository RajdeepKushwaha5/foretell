"""A visitor answers a few questions like a confused student, and Foretell predicts the next answers.

The predictions are locked before the new questions are answered: the visitor gets their hash first and
the predictions afterwards, so the browser can check that nothing was changed. Fixed rules, no AI.
"""

from __future__ import annotations

import json
import math
import random
import secrets
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from hashlib import sha256
from typing import Any

from foretell.errors import Refused
from foretell.exam.mistakes import LIBRARY, Question, read_answer, shows, solve
from foretell.exam.questions import make_question
from foretell.exam.scoring import verdict

RULES = ("bottom_only", "straight_across", "bigger_bottom", "big_bottom_big_value")
FIRST_TOPICS = ("add_unlike", "add_unlike", "compare", "compare", "add_like")
SHOWING, CONTROLS = 3, 2
MIN_WRONG = 2
BIGGEST_NUMBER, BIGGEST_BOTTOM = 6, 12  # sums a visitor can do in their head
KEEP_SECONDS = 15 * 60
MAX_GAMES = 500
EXAMPLE = {
    "bottom_only": Question("add_unlike", (1, 2, 1, 3)),
    "straight_across": Question("add_unlike", (1, 2, 1, 3)),
    "bigger_bottom": Question("add_unlike", (1, 2, 1, 3)),
    "big_bottom_big_value": Question("compare", (1, 2, 1, 5)),
}


@dataclass
class Game:
    first: list[Question]
    started: float
    rule: str = ""
    next: list[Question] = field(default_factory=list)
    locked: str = ""  # the exact text whose hash the visitor got


def expects(question: Question, rule: str | None) -> str:
    return solve(question, rule).key


def _easy(question: Question) -> bool:
    a, b, c, *rest = question.numbers
    if max(question.numbers) > BIGGEST_NUMBER:
        return False
    if question.topic == "add_like":
        return True
    # People who change only the bottom number don't do it when comparing, so those questions are left out.
    fair = question.topic != "compare" or not (b == rest[0] or shows(question, "bottom_only"))
    return fair and math.lcm(b, rest[0]) <= BIGGEST_BOTTOM


def _draw(rng: random.Random, topics: Sequence[str]) -> Question:
    while True:
        question = make_question(rng, rng.choice(topics))
        if _easy(question):
            return question


def _tells_rules_apart(questions: Sequence[Question]) -> bool:
    patterns = {tuple(expects(q, rule) for q in questions) for rule in RULES}
    return len(patterns) == len(RULES) and all(sum(shows(q, rule) for q in questions) >= MIN_WRONG for rule in RULES)


def first_questions(rng: random.Random) -> list[Question]:
    while True:
        questions = [_draw(rng, [topic]) for topic in FIRST_TOPICS]
        if len(set(questions)) == len(questions) and _tells_rules_apart(questions):
            return questions


def next_questions(rng: random.Random, rule: str, used: Sequence[Question]) -> list[Question]:
    """New questions: some where the rule goes wrong, and some where it doesn't."""
    found: list[Question] = []
    for wanted, topics, should_show in (
        (SHOWING, ["compare"] if rule == "big_bottom_big_value" else ["add_unlike"], True),
        (CONTROLS, list(dict.fromkeys(FIRST_TOPICS)), False),
    ):
        until = len(found) + wanted
        while len(found) < until:
            question = _draw(rng, topics)
            if question not in used and question not in found and shows(question, rule) == should_show:
                found.append(question)
    rng.shuffle(found)
    return found


def read_answers(questions: Sequence[Question], answers: Sequence[object]) -> list[str]:
    if len(answers) != len(questions):
        raise Refused("BAD_FORM", "Answer every question.")
    try:
        return [read_answer(q, a).key for q, a in zip(questions, answers, strict=True)]
    except ValueError as problem:
        raise Refused("BAD_FORM", f"{problem}.") from None


def find_rule(questions: Sequence[Question], wrote: Sequence[str]) -> str | None:
    """The one rule that explains every answer, right and wrong. A near fit isn't enough to name a cause."""
    fits = [rule for rule in RULES if [expects(q, rule) for q in questions] == list(wrote)]
    return fits[0] if len(fits) == 1 else None


class Games:
    def __init__(self, clock: Callable[[], float] = time.time) -> None:
        self._games: dict[str, Game] = {}
        self._clock, self._guard = clock, threading.Lock()

    def start(self) -> dict[str, Any]:
        game, name = Game(first_questions(random.SystemRandom()), self._clock()), secrets.token_urlsafe(16)
        with self._guard:
            old = [n for n, g in self._games.items() if self._clock() - g.started > KEEP_SECONDS]
            for n in old or (list(self._games)[:1] if len(self._games) >= MAX_GAMES else []):
                del self._games[n]
            self._games[name] = game
        rules = [
            {
                "id": r,
                "name": LIBRARY[r].name,
                "example": f"{EXAMPLE[r].text} → {solve(EXAMPLE[r], r).text}"
                if EXAMPLE[r].topic != "compare"
                else f"{EXAMPLE[r].text} {solve(EXAMPLE[r], r).text}",
            }
            for r in RULES
        ]
        return {"game": name, "questions": [shown(q) for q in game.first], "rules": rules}

    def lock(self, name: str, answers: Sequence[object]) -> dict[str, Any]:
        game = self._game(name)
        if game.locked:
            raise Refused("WRONG_STEP", "These predictions are already locked.")
        wrote = read_answers(game.first, answers)
        wrong = sum(w != expects(q, None) for q, w in zip(game.first, wrote, strict=True))
        if wrong == 0:
            return {"found": False, "reason": "Every answer is right, so there is no mistake to find."}
        rule = find_rule(game.first, wrote) if wrong >= MIN_WRONG else None
        if rule is None:
            return {
                "found": False,
                "reason": "None of the rules Foretell knows explains all five answers. It says so instead of guessing.",
            }
        questions = next_questions(random.SystemRandom(), rule, game.first)
        predicted = [solve(q, rule).text for q in questions]
        locked = json.dumps({"rule": rule, "predictions": predicted, "salt": secrets.token_hex(16)})
        with self._guard:
            if game.locked:
                raise Refused("WRONG_STEP", "These predictions are already locked.")
            game.rule, game.next, game.locked = rule, questions, locked
        return {
            "found": True,
            "questions": [shown(q) for q in questions],
            "hash": sha256(locked.encode()).hexdigest(),
        }

    def reveal(self, name: str, answers: Sequence[object]) -> dict[str, Any]:
        game = self._game(name)
        if not game.locked:
            raise Refused("WRONG_STEP", "Nothing is locked yet.")
        wrote = read_answers(game.next, answers)
        with self._guard:
            self._games.pop(name, None)  # one reveal for each lock
        hits = [w == expects(q, game.rule) for q, w in zip(game.next, wrote, strict=True)]
        cause = LIBRARY[game.rule]
        return {
            "locked": game.locked,
            "rule": cause.name,
            "note": cause.note,
            "rows": [
                {"question": q.text, "predicted": solve(q, game.rule).text, "correct": solve(q).text, "hit": hit}
                for q, hit in zip(game.next, hits, strict=True)
            ],
            "hits": sum(hits),
            "total": len(hits),
            "verdict": verdict(sum(hits), len(hits)),
        }

    def _game(self, name: str) -> Game:
        with self._guard:
            game = self._games.get(name)
        if game is None or self._clock() - game.started > KEEP_SECONDS:
            raise Refused("NOT_FOUND", "This round is over. Start again.")
        return game


def shown(question: Question) -> dict[str, Any]:
    a = question.numbers
    options = [f"{a[0]}/{a[1]}", f"{a[2]}/{a[3]}"] if question.topic == "compare" else []
    return {"text": question.text, "options": options}
