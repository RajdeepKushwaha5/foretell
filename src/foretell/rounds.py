"""The test itself: picking questions, revealing answers and counting which predictions came true."""

from __future__ import annotations

from typing import Any

from sqlalchemy import Connection, insert, select, update

from foretell.board import claims_of, get, ref, set_job
from foretell.db import agents, challenges, entries, predictions, tests
from foretell.exam.mistakes import Question
from foretell.exam.scoring import PASSED, UNCLEAR, confirmed_students, verdict
from foretell.network import CHALLENGER, FINDER, Change, Network
from foretell.settings import policy


def _belief(db: Connection, claim: Any, skill: str) -> str | None:
    if skill == FINDER:
        return str(claim.body["mistake"])
    return db.execute(select(challenges.c.rival).where(challenges.c.claim_id == claim.id)).scalar()


def questions_waiting(db: Connection, job: Any, sender: Any) -> list[dict[str, Any]]:
    """Questions this agent still has to predict. The answers aren't here because they don't exist yet."""
    waiting = []
    for e in claims_of(db, job.id, "LOCKED"):
        belief = _belief(db, e, sender.skill)
        done = db.execute(
            select(predictions.c.number).where(
                predictions.c.claim_id == e.id, predictions.c.round == job.round, predictions.c.agent_id == sender.id
            )
        ).first()
        rows = db.execute(
            select(tests).where(tests.c.claim_id == e.id, tests.c.round == job.round).order_by(tests.c.number)
        ).all()
        if belief and rows and not done:
            waiting.append(
                {
                    "claim_id": e.id,
                    "mistake": belief,
                    "questions": [{"student": r.student, "question": r.question} for r in rows],
                }
            )
    return waiting


def make_tests(net: Network, c: Change, job: Any, claims: list[Any]) -> None:
    for claim in claims:
        challenge = c.db.execute(select(challenges).where(challenges.c.claim_id == claim.id)).one()
        items = net.desk.pick(
            job.class_ref,
            ref(job.id),
            f"{job.claims_hash}:{claim.id}",
            job.challenge_hash,
            job.round,
            claim.body["group"],
            claim.body["mistake"],
            [Question.from_json(q) for q in challenge.questions],
            asked_before(c.db, job.id, claim.id, job.round),
        )
        c.db.execute(
            insert(tests),
            [
                {
                    "claim_id": claim.id,
                    "round": job.round,
                    "number": n,
                    "job_id": job.id,
                    "student": i.student,
                    "question": i.question.to_json(),
                    "shows_mistake": int(i.shows_mistake),
                }
                for n, i in enumerate(items)
            ],
        )
        c.log(
            "questions_picked",
            f"{len(items)} test questions worked out from the locked secret, claim and challenge",
            job.id,
            actor="Exam Desk",
            claim_id=claim.id,
            round=job.round,
            count=len(items),
        )


def everyone_predicted(db: Connection, job: Any) -> bool:
    for skill, agent in ((FINDER, job.finder_id), (CHALLENGER, job.challenger_id)):
        person = db.execute(select(agents).where(agents.c.id == agent)).one()
        if person.skill == skill and questions_waiting(db, job, person):
            return False
    return True


def silent_predictor(db: Connection, job: Any) -> str | None:
    for agent in (job.finder_id, job.challenger_id):
        person = db.execute(select(agents).where(agents.c.id == agent)).first()
        if person and questions_waiting(db, job, person):
            return str(person.id)
    return None


def score_rows(db: Connection, claim_id: int, agent: str) -> list[dict[str, Any]]:
    """Every revealed question with one agent's prediction beside the real answer."""
    joined = tests.join(
        predictions,
        (tests.c.claim_id == predictions.c.claim_id)
        & (tests.c.round == predictions.c.round)
        & (tests.c.number == predictions.c.number),
    )
    query = (
        select(tests, predictions.c.answer_text.label("expected"), predictions.c.answer_key.label("expected_key"))
        .select_from(joined)
        .where(tests.c.claim_id == claim_id, predictions.c.agent_id == agent, tests.c.answer_key.is_not(None))
        .order_by(tests.c.round, tests.c.number)
    )
    return [
        {
            "round": r.round,
            "number": r.number,
            "student": r.student,
            "question": Question.from_json(r.question).text,
            "expected": r.expected,
            "real": r.answer_text,
            "hit": r.expected_key == r.answer_key,
            "shows_mistake": bool(r.shows_mistake),
        }
        for r in db.execute(query)
    ]


def _judge(c: Change, job: Any, claim: Any) -> str:
    rows = score_rows(c.db, claim.id, job.finder_id)
    rival_rows = score_rows(c.db, claim.id, job.challenger_id)
    hits = sum(r["hit"] for r in rows)
    outcome = verdict(hits, len(rows))
    body = {
        **claim.body,
        "hits": hits,
        "total": len(rows),
        "rival_hits": sum(r["hit"] for r in rival_rows),
        "rival_total": len(rival_rows),
        "confirmed": confirmed_students(rows) if outcome == PASSED else [],
    }
    c.db.execute(update(entries).where(entries.c.id == claim.id).values(body=body))
    c.log(
        "answers_revealed",
        f"{hits} of {len(rows)} predictions were exactly right: {outcome.lower()}",
        job.id,
        actor="Exam Desk",
        claim_id=claim.id,
        outcome=outcome,
        hits=hits,
        total=len(rows),
        rival_hits=body["rival_hits"],
        confirmed=body["confirmed"],
    )
    return outcome


def reveal(net: Network, c: Change, job: Any) -> bool:
    """The students' answers appear only now, after every prediction is locked. False means a retest started."""
    unclear = []
    for claim in claims_of(c.db, job.id, "LOCKED"):
        rows = c.db.execute(
            select(tests).where(tests.c.claim_id == claim.id, tests.c.round == job.round).order_by(tests.c.number)
        ).all()
        answers = net.desk.reveal(
            job.class_ref, ref(job.id), [(r.student, Question.from_json(r.question)) for r in rows]
        )
        for row, answer in zip(rows, answers, strict=True):
            c.db.execute(
                update(tests)
                .where(tests.c.claim_id == claim.id, tests.c.round == job.round, tests.c.number == row.number)
                .values(answer_text=answer.text, answer_key=answer.key)
            )
        outcome = _judge(c, job, claim)
        if outcome == UNCLEAR and job.round <= policy()["test"]["max_retests"]:
            unclear.append(claim)
        else:
            c.db.execute(update(entries).where(entries.c.id == claim.id).values(status=outcome, tested_at=c.now))
    if unclear:
        set_job(c, job.id, round=job.round + 1, state="PREDICTING")
        c.log("retest", "Unclear result: one more round, and both rounds are added together", job.id, actor="Exam Desk")
        make_tests(net, c, get(c.db, job.id), unclear)
        return False
    return True


def asked_before(db: Connection, job_id: int, claim_id: int, round_number: int) -> list[Question]:
    """Every question this job asked for earlier claims, or for this claim in an earlier round."""
    earlier = (tests.c.claim_id < claim_id) | ((tests.c.claim_id == claim_id) & (tests.c.round < round_number))
    rows = db.execute(
        select(tests.c.question)
        .where(tests.c.job_id == job_id, earlier)
        .order_by(tests.c.claim_id, tests.c.round, tests.c.number)
    ).scalars()
    return [Question.from_json(q) for q in rows]
