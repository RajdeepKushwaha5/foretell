"""Builds a made-up class. The same seed always gives the same class."""

from __future__ import annotations

import hashlib
import json
import random
from dataclasses import dataclass
from fractions import Fraction

from foretell.exam.mistakes import OUTSIDE_LIBRARY, Answer, Question, solve
from foretell.exam.questions import make_question
from foretell.settings import policy

FIRST_QUESTION = Question("add_unlike", (1, 2, 1, 3))
DEFAULT_GROUPS: tuple[tuple[str | None, int], ...] = (
    ("bottom_only", 8),
    ("straight_across", 3),
    ("facts_7_8", 2),
    (OUTSIDE_LIBRARY, 1),
    (None, 10),
)
# The paper every student has already taken: topic and how many questions.
PAPER = (
    ("times_facts", 2),
    ("lcm", 2),
    ("equivalent", 2),
    ("simplify", 2),
    ("compare", 2),
    ("add_like", 2),
    ("add_unlike", 5),
    ("mixed", 2),
    ("subtract", 2),
    ("multiply", 3),
    ("divide", 2),
)
RELATED_BOTTOMS = 3  # sums such as 1/2 + 1/4, where different mistakes can give the same answer
NAMES = (
    "Aarvi Demo",
    "Bodhi Demo",
    "Charvi Demo",
    "Dhruvi Demo",
    "Eshan Demo",
    "Farhan Demo",
    "Gauri Demo",
    "Hetal Demo",
    "Ishaan Demo",
    "Jiya Demo",
    "Kavin Demo",
    "Lavanya Demo",
    "Mihir Demo",
    "Navya Demo",
    "Ojas Demo",
    "Pari Demo",
    "Qadir Demo",
    "Riya Demo",
    "Samar Demo",
    "Tanvi Demo",
    "Urvi Demo",
    "Vihaan Demo",
    "Wafa Demo",
    "Yash Demo",
)


@dataclass(frozen=True)
class Student:
    code: str
    name: str
    hidden_mistake: str | None


@dataclass(frozen=True)
class PastAnswer:
    id: str
    student: str
    question: Question
    answer: Answer


@dataclass(frozen=True)
class Classroom:
    seed: int
    students: tuple[Student, ...]
    answers: tuple[PastAnswer, ...]

    @property
    def paper(self) -> tuple[Question, ...]:
        return tuple(dict.fromkeys(a.question for a in self.answers))

    def hidden(self, code: str) -> str | None:
        return next(s.hidden_mistake for s in self.students if s.code == code)

    def hidden_hash(self, salt: str) -> str:
        """Published before any claim, so the hidden students can't be swapped later."""
        body = json.dumps([[s.code, s.hidden_mistake] for s in self.students])
        return hashlib.sha256(f"{salt}|{self.seed}|{body}".encode()).hexdigest()


def write_answer(seed: str, student: Student, question: Question) -> Answer:
    """What this student writes. Random slips depend only on the seed, student and question."""
    digest = hashlib.sha256(f"{seed}|{student.code}|{question.to_json()}".encode()).hexdigest()
    rng = random.Random(int(digest, 16))
    usual = solve(question, student.hidden_mistake)
    if rng.random() >= policy()["classroom"]["slip_rate"]:
        return usual
    return _slip(rng, question, usual)


def _slip(rng: random.Random, question: Question, usual: Answer) -> Answer:
    if question.topic == "compare":
        a, b, c, d = question.numbers
        return Answer(f"{c}/{d}", "second") if usual.key == "first" else Answer(f"{a}/{b}", "first")
    step = rng.choice((1, 2))
    if "/" not in usual.text:
        return Answer(str(int(usual.text) + step), str(int(usual.text) + step))
    whole, _, fraction = usual.text.rpartition(" ")
    top, bottom = (int(n) for n in fraction.split("/"))
    text = f"{whole} {top + step}/{bottom}".strip()
    value = Fraction(top + step, bottom) + (int(whole) if whole else 0)
    return Answer(text, text if question.topic == "simplify" else str(value))


def make_class(seed: int, groups: tuple[tuple[str | None, int], ...] = DEFAULT_GROUPS) -> Classroom:
    rng = random.Random(f"class-{seed}")
    hidden = [mistake for mistake, count in groups for _ in range(count)]
    rng.shuffle(hidden)
    students = tuple(Student(f"S{i + 1:02d}", NAMES[i % len(NAMES)], mistake) for i, mistake in enumerate(hidden))
    paper = [FIRST_QUESTION]
    while len(paper) <= RELATED_BOTTOMS:
        question = make_question(rng, "add_unlike")
        _, b, _, d = question.numbers
        if question not in paper and max(b, d) % min(b, d) == 0:
            paper.append(question)
    for topic, count in PAPER:
        wanted = count - 1 - RELATED_BOTTOMS if topic == "add_unlike" else count
        while wanted:
            question = make_question(rng, topic)
            if question not in paper:
                paper.append(question)
                wanted -= 1
    answers = tuple(
        PastAnswer(f"ans_{s.code}_{n:02d}", s.code, q, write_answer(f"past-{seed}", s, q))
        for s in students
        for n, q in enumerate(paper)
    )
    return Classroom(seed, students, answers)


def failing(classroom: Classroom, topic: str) -> list[str]:
    """Students who got at least half of a topic's questions wrong."""
    result = []
    for student in classroom.students:
        marks = [
            a.answer.key == solve(a.question).key
            for a in classroom.answers
            if a.student == student.code and a.question.topic == topic
        ]
        if marks and marks.count(False) * 2 >= len(marks):
            result.append(student.code)
    return result
