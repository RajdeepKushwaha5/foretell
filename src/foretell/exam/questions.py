"""Makes questions and works out which ones a claim is tested on.

Nobody chooses test questions by hand. They follow from the Exam Desk's secret number,
the locked claim and the locked challenge, so anyone can work them out again later.
"""

from __future__ import annotations

import hashlib
import random
from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction
from math import gcd

from foretell.exam.mistakes import ASKABLE, SHOWS_IN, Question, shows, solve
from foretell.settings import policy


@dataclass(frozen=True)
class ExamItem:
    student: str
    question: Question
    shows_mistake: bool


def make_question(rng: random.Random, topic: str | None = None) -> Question:
    topic = topic or rng.choice(ASKABLE)
    while True:
        numbers = _draw(rng, topic)
        if numbers:
            return Question(topic, numbers)


def _draw(rng: random.Random, topic: str) -> tuple[int, ...] | None:
    b, d = rng.randint(2, 9), rng.randint(2, 9)
    a, c = rng.randint(1, b - 1), rng.randint(1, d - 1)
    if topic == "times_facts":
        return rng.randint(3, 9), rng.randint(3, 9)
    if topic == "lcm":
        x, y = rng.randint(4, 12), rng.randint(4, 12)
        return (x, y) if x != y and gcd(x, y) > 1 else None
    if topic == "equivalent":
        return a, b, rng.randint(2, 9)
    if topic == "simplify":
        k = rng.randint(2, 6)
        return (a * k, b * k) if gcd(a, b) == 1 and a * k > 1 else None
    if topic == "add_like":
        return (a, rng.randint(1, b - 1), b) if b > 2 else None
    if topic == "mixed":
        other = rng.randint(1, b - 1)
        return (rng.randint(1, 5), a, other, b) if a + other < b else None
    if topic == "subtract":
        w2 = rng.randint(1, 4)
        other = rng.randint(1, b - 1)
        return (w2 + rng.randint(1, 4), a, w2, other, b) if a != other else None
    if b == d or Fraction(a, b) == Fraction(c, d):
        return None
    return a, b, c, d


def _rng(secret: str, claim_hash: str, challenge_hash: str, round_number: int) -> random.Random:
    seed = hashlib.sha256(f"{secret}|{claim_hash}|{challenge_hash}|{round_number}".encode()).hexdigest()
    return random.Random(int(seed, 16))


def _showing(rng: random.Random, mistake: str, used: set[Question]) -> Question:
    while True:
        question = make_question(rng, rng.choice(SHOWS_IN[mistake]))
        if question not in used and shows(question, mistake):
            return question


def _control(rng: random.Random, mistake: str, used: set[Question]) -> Question:
    while True:
        question = make_question(rng)
        if question not in used and not shows(question, mistake):
            return question


def pick_test(
    *,
    secret: str,
    claim_hash: str,
    challenge_hash: str,
    round_number: int,
    group: Sequence[str],
    mistake: str,
    suggested: Sequence[Question] = (),
    already_seen: Sequence[Question] = (),
) -> list[ExamItem]:
    """Every student gets a question that would show the mistake. Controls are added on top."""
    rules = policy()["test"]
    rng = _rng(secret, claim_hash, challenge_hash, round_number)
    used = set(already_seen)
    students = sorted(group)
    rng.shuffle(students)

    # The Challenger fills at most half of the showing questions. The rest are the network's own.
    allowed = max(2, len(students) // 2)
    offered = [q for q in dict.fromkeys(suggested) if q not in used and shows(q, mistake)][:allowed]

    showing_needed = len(students)
    while showing_needed + max(2, showing_needed * rules["controls_per_three"] // 3) < rules["min_questions"]:
        showing_needed += 1
    items: list[ExamItem] = []
    for i in range(showing_needed):
        question = offered[i] if i < len(offered) else _showing(rng, mistake, used)
        used.add(question)
        items.append(ExamItem(students[i % len(students)], question, True))
    for i in range(max(2, showing_needed * rules["controls_per_three"] // 3)):
        question = _control(rng, mistake, used)
        used.add(question)
        items.append(ExamItem(students[i % len(students)], question, False))
    rng.shuffle(items)
    return items


def separating_questions(rng: random.Random, claim: str, rival: str, count: int) -> list[Question]:
    """Questions where the two explanations expect different answers."""
    found: list[Question] = []
    for _ in range(4000):
        question = make_question(rng, rng.choice(SHOWS_IN[claim]))
        differs = solve(question, claim).key != solve(question, rival).key
        if differs and shows(question, claim) and question not in found:
            found.append(question)
            if len(found) == count:
                break
    return found
