"""Read-only pictures of the network for the teacher's page. Nothing here changes anything."""

from __future__ import annotations

from typing import Any

from sqlalchemy import Connection, func, select

from foretell import board, rounds
from foretell.db import agents, challenges, controls, entries, history, predictions, results, reviews, tests
from foretell.db import jobs as job_table
from foretell.errors import Refused
from foretell.exam.mistakes import ASKABLE, LIBRARY, Question, solve
from foretell.exam.students import FIRST_QUESTION
from foretell.memory import as_json
from foretell.network import Network
from foretell.settings import policy, topics, unlocks
from foretell.trust import ordinary_stars, trust_of


def state(net: Network) -> dict[str, Any]:
    with net.read() as db:
        offset = db.execute(select(controls.c.value).where(controls.c.name == "clock_offset")).scalar()
        latest = db.execute(select(func.max(job_table.c.id)).where(job_table.c.kind == "real")).scalar()
        return {
            "stopped": net.stopped(db),
            "now": net._now(db),
            "days_moved": round(float(offset or 0) / 86400, 1),
            "latest_job": latest,
            "history_records": db.execute(select(func.max(history.c.number))).scalar() or 0,
            "agents": db.execute(select(func.count()).select_from(agents)).scalar_one(),
        }


def reference() -> dict[str, Any]:
    """Names and settings the page needs once."""
    return {
        "topics": [
            {
                "id": t.id,
                "name": t.name,
                "needs": list(t.needs),
                "unlocks": len(unlocks(t.id)),
                "askable": t.id in ASKABLE,
            }
            for t in topics().values()
        ],
        "mistakes": {m.id: {"name": m.name, "teach_first": m.teach_first} for m in LIBRARY.values()},
        "policy": policy(),
    }


def classroom(net: Network, class_ref: str, topic: str) -> dict[str, Any]:
    """The class as the teacher sees it. Hidden mistakes are never part of this."""
    try:
        names = net.desk.names(class_ref)
    except KeyError:
        raise Refused("NOT_FOUND", "Unknown class.") from None
    failing = set(net.desk.failing(class_ref, topic))
    wrong: dict[str, list[dict[str, str]]] = {code: [] for code in names}
    first: dict[str, str] = {}
    paper = []
    for a in net.desk.past_answers(class_ref):
        right = solve(a.question)
        if a.question not in paper:
            paper.append(a.question)
        if a.question == FIRST_QUESTION:
            first[a.student] = a.answer.text
        if a.answer.key != right.key:
            wrong[a.student].append(
                {"id": a.id, "question": a.question.text, "wrote": a.answer.text, "right": right.text}
            )
    return {
        "class_ref": class_ref,
        "topic": topic,
        "first_question": FIRST_QUESTION.text,
        "first_right": solve(FIRST_QUESTION).text,
        "questions": len(paper),
        "students": [
            {
                "code": code,
                "name": name,
                "failing": code in failing,
                "first_answer": first.get(code, ""),
                "wrong": wrong[code],
            }
            for code, name in names.items()
        ],
    }


def _names(db: Connection) -> dict[str, str]:
    return {r.id: r.name for r in db.execute(select(agents.c.id, agents.c.name))}


def _job_line(row: Any, names: dict[str, str]) -> dict[str, Any]:
    return {
        "id": row.id,
        "class_ref": row.class_ref,
        "topic": row.topic,
        "topic_name": topics()[row.topic].name,
        "kind": row.kind,
        "state": row.state,
        "round": row.round,
        "students": row.students,
        "note": row.note,
        "finder": names.get(row.finder_id),
        "challenger": names.get(row.challenger_id),
        "coach": names.get(row.coach_id),
        "opened_at": row.opened_at,
    }


def job_list(net: Network, kind: str = "real", limit: int = 50) -> list[dict[str, Any]]:
    with net.read() as db:
        names = _names(db)
        rows = db.execute(
            select(job_table).where(job_table.c.kind == kind).order_by(job_table.c.id.desc()).limit(limit)
        )
        return [_job_line(r, names) for r in rows]


def job(net: Network, job_id: int) -> dict[str, Any]:
    with net.read() as db:
        row, now, names = board.get(db, job_id), net._now(db), _names(db)
        mine = select(entries).where(entries.c.job_id == job_id).order_by(entries.c.id)
        found = as_json(db, db.execute(mine).all(), now)
        claims = [{**e, **_claim_details(db, e["id"], row)} for e in found if e["kind"] == "claim"]
        records = [
            dict(r)
            for r in db.execute(select(history).where(history.c.job_id == job_id).order_by(history.c.number)).mappings()
        ]
        revealed = any(r["action"] == "answers_revealed" for r in records)
        return {
            **_job_line(row, names),
            "secret_hash": row.secret_hash,
            "students_hash": row.students_hash,
            "secret": net.desk.secret(board.ref(job_id)) if revealed and row.state in _SAFE_TO_SHOW else None,
            "policy_hash": row.policy_hash,
            "claims": claims,
            "lessons": [e for e in found if e["kind"] == "lesson"],
            "plan": next((e for e in reversed(found) if e["kind"] == "plan"), None),
            "history": records,
        }


# The secret decides the questions, so it is shown only when no question can be picked any more.
_SAFE_TO_SHOW = ("NEEDS_COACH", "WRITING_LESSON", "WAITING_FOR_TEACHER", "DONE", "CLOSED")


def _claim_details(db: Connection, claim_id: int, job_row: Any) -> dict[str, Any]:
    """Before the reveal this shows only that predictions are locked, never what they say."""
    challenge = db.execute(select(challenges).where(challenges.c.claim_id == claim_id)).first()
    asked = db.execute(select(tests).where(tests.c.claim_id == claim_id).order_by(tests.c.round, tests.c.number)).all()
    author = db.execute(select(entries.c.author_id).where(entries.c.id == claim_id)).scalar_one()
    finder = rounds.score_rows(db, claim_id, author)
    rival = rounds.score_rows(db, claim_id, challenge.agent_id) if challenge else []
    expected = {(r["round"], r["number"]): r for r in finder}
    other = {(r["round"], r["number"]): r["expected"] for r in rival}
    locked = db.execute(
        select(func.count()).select_from(predictions).where(predictions.c.claim_id == claim_id)
    ).scalar_one()
    rows = []
    for t in asked:
        mine = expected.get((t.round, t.number))
        rows.append(
            {
                "round": t.round,
                "student": t.student,
                "question": Question.from_json(t.question).text,
                "expected": mine["expected"] if mine else None,
                "real": t.answer_text,
                "hit": mine["hit"] if mine else None,
                "rival_expected": other.get((t.round, t.number)),
                "shows_mistake": bool(t.shows_mistake),
            }
        )
    return {
        "tests": rows,
        "predictions_locked": locked,
        "challenge": None
        if challenge is None
        else {
            "rival": challenge.rival,
            "rival_name": LIBRARY[challenge.rival].name if challenge.rival else None,
            "reason": challenge.reason,
            "ok": bool(challenge.ok),
            "made_with": challenge.made_with,
            "check": challenge.check_note,
        },
    }


def agent_list(net: Network) -> list[dict[str, Any]]:
    with net.read() as db:
        found = []
        for a in db.execute(select(agents).where(agents.c.status != "waiting").order_by(agents.c.joined_at)):
            trust = trust_of(db, a.id)
            found.append(
                {
                    "id": a.id,
                    "name": a.name,
                    "owner_name": a.owner_name,
                    "skill": a.skill,
                    "permissions": a.permissions,
                    "max_group": a.max_group,
                    "status": a.status,
                    "warning": a.warning,
                    "expires_at": a.expires_at,
                    "public_key": a.public_key,
                    "trust": trust.score,
                    "passes": trust.passes,
                    "failures": trust.failures,
                    "stars": ordinary_stars(db, a.id),
                }
            )
    return sorted(found, key=lambda a: -a["trust"])


def agent(net: Network, agent_id: str) -> dict[str, Any]:
    known = next((a for a in agent_list(net) if a["id"] == agent_id), None)
    if known is None:
        raise Refused("UNKNOWN_AGENT")
    with net.read() as db:
        rows = db.execute(
            select(results).where(results.c.agent_id == agent_id).order_by(results.c.id.desc())
        ).mappings()
        said = db.execute(
            select(reviews).where(reviews.c.target_id == agent_id).order_by(reviews.c.id.desc()).limit(20)
        ).mappings()
        row = db.execute(select(agents).where(agents.c.id == agent_id)).one()
        return {
            **known,
            "no_trial": board.trial_problem(db, row),
            "results": [dict(r) for r in rows],
            "reviews": [dict(r) for r in said],
        }


def history_page(net: Network, before: int | None, limit: int, action: str = "") -> list[dict[str, Any]]:
    query = select(history).order_by(history.c.number.desc()).limit(limit)
    if before:
        query = query.where(history.c.number < before)
    if action:
        query = query.where(history.c.action == action)
    with net.read() as db:
        return [dict(r) for r in db.execute(query).mappings()]
