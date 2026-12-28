"""Scoring rules. No AI model and no agent ever decides whether a claim was right."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from foretell.exam.mistakes import LIBRARY, Question, shows, solve
from foretell.exam.students import PastAnswer
from foretell.settings import policy

PASSED, UNCLEAR, WRONG = "PASSED", "UNCLEAR", "WRONG"


@dataclass(frozen=True)
class Check:
    ok: bool
    reason: str


def verdict(hits: int, total: int) -> str:
    rules = policy()["test"]
    if total < rules["min_questions"]:
        raise ValueError("Too few questions to score")
    share = hits / total
    if share >= rules["pass_share"]:
        return PASSED
    return WRONG if share <= rules["wrong_share"] else UNCLEAR


def confirmed_students(rows: Sequence[Mapping[str, object]]) -> list[str]:
    """Students whose own answers all matched. This never changes the claim's score."""
    missed = {str(r["student"]) for r in rows if not r["hit"]}
    return sorted({str(r["student"]) for r in rows} - missed)


def wrong_answers(answers: Sequence[PastAnswer]) -> list[PastAnswer]:
    return [a for a in answers if a.answer.key != solve(a.question).key]


def fit(answers: Sequence[PastAnswer], mistake: str) -> float:
    """Share of all answers this mistake explains."""
    return sum(solve(a.question, mistake).key == a.answer.key for a in answers) / len(answers) if answers else 0.0


def wrong_fit(answers: Sequence[PastAnswer], mistake: str) -> float:
    """Share of only the wrong answers this mistake explains."""
    return fit(wrong_answers(answers), mistake)


def best_rivals(answers: Sequence[PastAnswer], claimed: str) -> tuple[list[str], float]:
    """The strongest other explanations, or an empty list when none is serious."""
    scores = {m: wrong_fit(answers, m) for m in LIBRARY if m != claimed}
    top = max(scores.values())
    if top < policy()["challenger"]["min_rival_fit"]:
        return [], top
    return sorted(m for m, s in scores.items() if s == top), top


def check_challenge(
    answers: Sequence[PastAnswer], claimed: str, rival: str | None, questions: Sequence[Question]
) -> Check:
    """Did the Challenger do serious work? Decided by code, whoever turns out to be right."""
    rivals, top = best_rivals(answers, claimed)
    if rival is None:
        if rivals:
            name = LIBRARY[rivals[0]].name.lower()
            return Check(False, f"Missed a serious rival. This explains {top:.0%} of the wrong answers: {name}")
        return Check(True, "Correct: no serious rival exists")
    if rival not in rivals:
        return Check(False, "The rival named isn't the best alternative")
    needed = policy()["challenger"]["min_separating_questions"]
    useful = {q for q in questions if solve(q, claimed).key != solve(q, rival).key}
    if len(useful) < needed:
        return Check(False, f"Only {len(useful)} questions separate the two explanations; {needed} are needed")
    return Check(True, f"Named the best rival, with {len(useful)} questions that separate the two")


def check_practice(mistake: str, practice: Sequence[tuple[Question, str]]) -> Check:
    """Every answer key must be right, and most questions must show the mistake."""
    if len(practice) < 4 or len({q for q, _ in practice}) != len(practice):
        return Check(False, "A lesson needs at least four different questions")
    for question, answer in practice:
        if answer != solve(question).text and answer != solve(question).key:
            return Check(False, f"Wrong answer key for {question.text}")
    showing = sum(shows(q, mistake) for q, _ in practice)
    if showing * 2 < len(practice):
        return Check(False, "Most questions don't practise the mistake")
    return Check(True, f"All {len(practice)} answer keys are right and {showing} questions practise the mistake")
