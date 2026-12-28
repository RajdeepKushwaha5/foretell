"""An agent: asks for work, thinks, and sends signed messages. Works in memory or over HTTP."""

from __future__ import annotations

import secrets
import time
from collections.abc import Callable
from typing import Any, Protocol

from foretell.exam.mistakes import LIBRARY, Question, read_answer, solve
from foretell.exam.students import PastAnswer
from foretell.identity import Key, agent_id

Send = Callable[[dict[str, Any]], dict[str, Any]]


class Brain(Protocol):
    label: str

    def find_causes(self, answers: list[PastAnswer], work: dict[str, Any] | None = None) -> list[dict[str, Any]]: ...
    def challenge(self, answers: list[PastAnswer], claim: dict[str, Any]) -> dict[str, Any]: ...
    def write_lesson(self, claim: dict[str, Any], note: str) -> dict[str, Any]: ...


class Agent:
    def __init__(
        self,
        name: str,
        owner_name: str,
        owner: Key,
        skill: str,
        send: Send,
        brain: Brain,
        key: Key | None = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.name, self.owner_name, self.skill, self.brain = name, owner_name, skill, brain
        self.key, self.owner, self._send, self._clock = key or Key(), owner, send, clock
        self.id = agent_id(self.key.public)

    def card(self, permissions: list[str], max_group: int = 40) -> dict[str, Any]:
        return {
            "name": self.name,
            "owner_name": self.owner_name,
            "public_key": self.key.public,
            "skill": self.skill,
            "permissions": permissions,
            "max_group": max_group,
            "expires_at": self._clock() + 90 * 86400,
        }

    def message(self, action: str, body: dict[str, Any], job_id: int | None = None) -> dict[str, Any]:
        message = {
            "agent_id": self.id,
            "job_id": job_id,
            "action": action,
            "body": body,
            "one_time_number": secrets.token_hex(12),
            "time": self._clock(),
        }
        return {**message, "signature": self.key.sign(message)}

    def send(self, action: str, body: dict[str, Any] | None = None, job_id: int | None = None) -> dict[str, Any]:
        return self._send(self.message(action, body or {}, job_id))

    def step(self) -> str | None:
        """Does one piece of work. Returns the step's name, or None when there is nothing to do."""
        work = self.send("next_work")["work"]
        if not work:
            return None
        steps: dict[str, Callable[[dict[str, Any]], None]] = {
            "find_cause": self._find_cause,
            "hire": self._hire,
            "challenge": self._challenge,
            "predict": self._predict,
            "write_lessons": self._write_lessons,
        }
        steps[work["step"]](work)
        return str(work["step"])

    def _answers(self, job_id: int) -> list[PastAnswer]:
        rows = self.send("read_answers", job_id=job_id)["answers"]
        result = []
        for r in rows:
            question = Question.from_json(r["question"])
            result.append(PastAnswer(r["id"], r["student"], question, read_answer(question, r["answer"])))
        return result

    def _find_cause(self, work: dict[str, Any]) -> None:
        claims = self.brain.find_causes(self._answers(work["job_id"]), work)
        self.send("submit_claims", {"claims": claims}, work["job_id"])

    def _hire(self, work: dict[str, Any]) -> None:
        self.send("hire", {"skill": work["skill"]}, work["job_id"])

    def _challenge(self, work: dict[str, Any]) -> None:
        answers = self._answers(work["job_id"])
        given = []
        for claim in work["claims"]:
            own = [a for a in answers if a.student in claim["group"]]
            given.append({"claim_id": claim["claim_id"], **self.brain.challenge(own, claim)})
        self.send("submit_challenges", {"challenges": given}, work["job_id"])

    def _predict(self, work: dict[str, Any]) -> None:
        """Works out what a student with the claimed mistake would write."""
        answers = {
            str(c["claim_id"]): [solve(Question.from_json(q["question"]), c["mistake"]).text for q in c["questions"]]
            for c in work["claims"]
        }
        self.send("submit_predictions", {"round": work["round"], "answers": answers}, work["job_id"])

    def _write_lessons(self, work: dict[str, Any]) -> None:
        lessons = [
            {"claim_id": c["claim_id"], **self.brain.write_lesson(c, work["note"] or "")} for c in work["claims"]
        ]
        self.send("submit_lessons", {"lessons": lessons}, work["job_id"])


class RulesBrain:
    """No AI model. Everything follows fixed rules."""

    label = "Rules"

    def find_causes(self, answers: list[PastAnswer], work: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        from foretell.brain.rules import find_groups

        groups, _ = find_groups(answers)
        return [
            {
                "group": list(g.students),
                "mistake": g.mistake,
                "teach_first": LIBRARY[g.mistake].teach_first,
                "evidence": list(g.evidence),
                "reason": f"This explains {len(g.evidence)} of their wrong answers.",
                "made_with": self.label,
            }
            for g in groups
            if g.mistake not in (work or {}).get("ruled_out", ())
        ]

    def challenge(self, answers: list[PastAnswer], claim: dict[str, Any]) -> dict[str, Any]:
        from foretell.brain.rules import challenge

        rival, questions = challenge(answers, claim["mistake"], f"challenge-{claim['claim_id']}")
        reason = (
            "It explains some of the same wrong answers."
            if rival
            else "Nothing else explains enough of their wrong answers."
        )
        return {
            "rival": rival,
            "reason": reason,
            "questions": [q.to_json() for q in questions],
            "made_with": self.label,
        }

    def write_lesson(self, claim: dict[str, Any], note: str) -> dict[str, Any]:
        from foretell.brain.rules import practice

        items = practice(claim["mistake"], f"lesson-{claim['claim_id']}-{note}")
        return {
            "note": LIBRARY[claim["mistake"]].note,
            "practice": [[q.to_json(), a] for q, a in items],
            "made_with": self.label,
        }
