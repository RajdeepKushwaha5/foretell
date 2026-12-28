"""Reasoning without AI. Works only from past answers, never from hidden causes."""

from __future__ import annotations

import random
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from foretell.exam.mistakes import LIBRARY, SHOWS_IN, Question, shows, solve
from foretell.exam.questions import make_question, separating_questions
from foretell.exam.scoring import best_rivals, fit, wrong_answers
from foretell.exam.students import PastAnswer
from foretell.settings import policy


@dataclass(frozen=True)
class Group:
    mistake: str
    students: tuple[str, ...]
    evidence: tuple[str, ...]


def diagnose(answers: Sequence[PastAnswer]) -> str | None:
    """The mistake that best explains one student's answers, or None for "I don't know"."""
    rules = policy()["finder"]
    wrong = wrong_answers(answers)
    explained = {m: sum(solve(a.question, m).key == a.answer.key for a in wrong) for m in LIBRARY}
    scores = {m: fit(answers, m) for m in LIBRARY if explained[m] >= rules["min_wrong_explained"]}
    if not scores:
        return None
    best = max(scores.values())
    leaders = [m for m, s in scores.items() if s == best]
    return leaders[0] if best >= rules["min_fit"] and len(leaders) == 1 else None


def find_groups(answers: Sequence[PastAnswer]) -> tuple[list[Group], list[str]]:
    """Groups students by cause. Also returns struggling students with no known cause."""
    by_student: Mapping[str, list[PastAnswer]] = _by_student(answers)
    found: dict[str, list[str]] = defaultdict(list)
    unknown = []
    for student, own in by_student.items():
        cause = diagnose(own)
        if cause:
            found[cause].append(student)
        elif len(wrong_answers(own)) >= 1 + policy()["finder"]["min_wrong_explained"]:
            unknown.append(student)
    groups = []
    for cause, students in sorted(found.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        evidence = tuple(
            a.id for s in students for a in wrong_answers(by_student[s]) if solve(a.question, cause).key == a.answer.key
        )
        groups.append(Group(cause, tuple(sorted(students)), evidence))
    return groups, sorted(unknown)


def _by_student(answers: Sequence[PastAnswer]) -> dict[str, list[PastAnswer]]:
    result: dict[str, list[PastAnswer]] = defaultdict(list)
    for answer in answers:
        result[answer.student].append(answer)
    return result


def challenge(answers: Sequence[PastAnswer], claimed: str, seed: str) -> tuple[str | None, list[Question]]:
    """The best other explanation for this group, with questions that separate the two."""
    rivals, _ = best_rivals(answers, claimed)
    if not rivals:
        return None, []
    return rivals[0], questions_against(claimed, rivals[0], seed)


def questions_against(claimed: str, rival: str, seed: str) -> list[Question]:
    """Questions where the two explanations expect different answers."""
    return separating_questions(random.Random(seed), claimed, rival, 4)


def practice(mistake: str, seed: str) -> list[tuple[Question, str]]:
    """Six questions: four that practise the mistake and two easier ones."""
    rng = random.Random(seed)
    chosen: list[Question] = []
    while len(chosen) < 6:
        want_showing = len(chosen) < 4
        question = make_question(rng, rng.choice(SHOWS_IN[mistake]))
        # Some mistakes show in every question of their topic, so easier ones may come from elsewhere.
        if not want_showing and shows(question, mistake):
            question = make_question(rng)
        if question not in chosen and shows(question, mistake) == want_showing:
            chosen.append(question)
    return [(q, solve(q).text) for q in chosen]
