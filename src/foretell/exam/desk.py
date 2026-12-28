"""The Exam Desk holds the hidden students and the secret numbers.

The rest of the network can ask for past answers, a test, or a reveal. It can't ask for a
hidden cause. Secrets are worked out from the desk's own key, so they never enter the database.
"""

from __future__ import annotations

import hashlib
import hmac
import random
from collections.abc import Collection, Sequence
from functools import lru_cache

from foretell.exam.mistakes import LIBRARY, OUTSIDE_LIBRARY, Answer, Question
from foretell.exam.questions import ExamItem, pick_test
from foretell.exam.students import Classroom, PastAnswer, failing, make_class, write_answer

DEMO_SEED = 9
SMALLEST_FAILING_GROUP = 8
_PRACTICE = (
    (("bottom_only", 3), ("straight_across", 2), (None, 3)),
    (("bigger_bottom", 3), ("straight_across", 2), (None, 3)),
)


@lru_cache(maxsize=256)
def _classroom(class_ref: str, demo_seed: int) -> Classroom:
    if class_ref == "7B":
        return make_class(demo_seed)
    kind, _, number = class_ref.partition("-")
    if kind not in ("practice", "class") or not number.isdigit():
        raise KeyError(class_ref)
    seed = 10_000 + int(number) if kind == "practice" else 50_000 + int(number)
    return make_class(seed, _PRACTICE[int(number) % 2]) if kind == "practice" else make_class(seed)


@lru_cache(maxsize=256)
def _secret_classroom(class_ref: str, seed: int) -> Classroom:
    """A class nobody can work out from this public code, because the seed comes from the desk's key."""
    kind, _, number = class_ref.partition("-")
    if kind not in ("practice", "class") or not number.isdigit():
        raise KeyError(class_ref)
    if kind == "practice":
        return make_class(seed, _PRACTICE[int(number) % 2])
    rng = random.Random(seed)
    while True:
        first, second, third = rng.sample(sorted(LIBRARY), 3)
        room = make_class(rng.getrandbits(64), ((first, 8), (second, 3), (third, 2), (OUTSIDE_LIBRARY, 1), (None, 10)))
        if len(failing(room, "add_unlike")) >= SMALLEST_FAILING_GROUP:
            return room


class ExamDesk:
    """With `secret_classes`, only class 7B is the fixed one that the saved AI replies were made for."""

    def __init__(self, key: str, demo_seed: int = DEMO_SEED, *, secret_classes: bool = False) -> None:
        self._key = key.encode()
        self._demo_seed = demo_seed
        self._secret_classes = secret_classes

    def _room(self, class_ref: str) -> Classroom:
        if self._secret_classes and class_ref != "7B":
            return _secret_classroom(class_ref, int(self._derive("class", class_ref), 16))
        return _classroom(class_ref, self._demo_seed)

    def _derive(self, purpose: str, job_ref: str) -> str:
        return hmac.new(self._key, f"{purpose}|{job_ref}".encode(), hashlib.sha256).hexdigest()

    def lock(self, class_ref: str, job_ref: str) -> tuple[str, str]:
        """Published before any claim: a hash of the secret number and one of the hidden students."""
        secret = hashlib.sha256(self._derive("secret", job_ref).encode()).hexdigest()
        return secret, self._room(class_ref).hidden_hash(self._derive("salt", job_ref))

    def names(self, class_ref: str) -> dict[str, str]:
        """For the teacher only."""
        return {s.code: s.name for s in self._room(class_ref).students}

    def failing(self, class_ref: str, topic: str) -> list[str]:
        return failing(self._room(class_ref), topic)

    def past_answers(self, class_ref: str, students: Collection[str] | None = None) -> list[PastAnswer]:
        return [a for a in self._room(class_ref).answers if students is None or a.student in students]

    def pick(
        self,
        class_ref: str,
        job_ref: str,
        claim_hash: str,
        challenge_hash: str,
        round_number: int,
        group: Sequence[str],
        mistake: str,
        suggested: Sequence[Question],
        used: Sequence[Question],
    ) -> list[ExamItem]:
        """`used` holds questions already asked in this job. Their answers are known, so they can't be asked again."""
        return pick_test(
            secret=self._derive("secret", job_ref),
            claim_hash=claim_hash,
            challenge_hash=challenge_hash,
            round_number=round_number,
            group=group,
            mistake=mistake,
            suggested=suggested,
            already_seen=(*self._room(class_ref).paper, *used),
        )

    def reveal(self, class_ref: str, job_ref: str, items: Sequence[tuple[str, Question]]) -> list[Answer]:
        """The students' answers. The network calls this only after every prediction is locked."""
        students = {s.code: s for s in self._room(class_ref).students}
        seed = self._derive("answers", job_ref)
        return [write_answer(seed, students[code], question) for code, question in items]

    def secret(self, job_ref: str) -> str:
        """Published after the reveal, so anyone can work out the same questions."""
        return self._derive("secret", job_ref)
