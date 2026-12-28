"""Shared steps for one job: reading it, saving it, hiring for it and closing it."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from sqlalchemy import Connection, func, select, update

from foretell.db import agents, challenges, entries, jobs, results
from foretell.discovery import FINISHED, rank
from foretell.errors import Refused
from foretell.exam.scoring import PASSED, UNCLEAR, WRONG
from foretell.network import CHALLENGER, COACH, FINDER, Change, add_result
from foretell.settings import policy

ROLE_COLUMN = {FINDER: "finder_id", CHALLENGER: "challenger_id", COACH: "coach_id"}
LEARNING = ("practice", "trial")  # jobs that exist so that a new agent can show what it can do


def ref(job_id: int) -> str:
    return f"job_{job_id}"


def get(db: Connection, job_id: int) -> Any:
    row = db.execute(select(jobs).where(jobs.c.id == job_id)).first() if type(job_id) is int else None
    if row is None:
        raise Refused("NOT_FOUND")
    return row


def set_job(c: Change, job_id: int, **values: Any) -> None:
    if "state" in values:
        values["step_since"] = c.now
    c.db.execute(update(jobs).where(jobs.c.id == job_id).values(**values))


def name_of(db: Connection, agent: str | None) -> str:
    return db.execute(select(agents.c.name).where(agents.c.id == agent)).scalar() or "nobody"


def claims_of(db: Connection, job_id: int, status: str) -> list[Any]:
    return list(
        db.execute(
            select(entries)
            .where(entries.c.job_id == job_id, entries.c.kind == "claim", entries.c.status == status)
            .order_by(entries.c.id)
        )
    )


def close(c: Change, job_id: int, note: str) -> None:
    set_job(c, job_id, state="CLOSED", note=note)
    c.log("job_closed", note, job_id, actor="Network")


def score_agent(c: Change, job: Any, agent: str, passed: bool | None, reason: str) -> None:
    """None means no change, for example when the honest answer was that no rival exists."""
    if passed is None:
        return
    if passed and job.kind in LEARNING and passes_from(c.db, agent, job.kind) >= pass_limit(job.kind):
        return  # experienced agents can help newcomers but earn nothing more from it
    if add_result(c, agent, f"{job.class_ref}:{job.topic}", passed=passed, reason=reason, job_id=job.id):
        c.log(
            "trust_changed",
            f"{name_of(c.db, agent)} earned a {'pass' if passed else 'failure'}. {reason}",
            job.id,
            actor="Exam Desk",
            agent_id=agent,
            passed=passed,
        )


def pass_limit(kind: str) -> int:
    """How many passes from practice cases or trial jobs can ever count for one agent."""
    return int(policy()["trust"][f"{kind}_passes"])


def passes_from(db: Connection, agent: str, kind: str) -> int:
    """How many passes from this kind of job already count for this agent."""
    return db.execute(
        select(func.count())
        .select_from(results.join(jobs, results.c.job_id == jobs.c.id))
        .where(results.c.agent_id == agent, results.c.passed == 1, jobs.c.kind == kind)
    ).scalar_one()


def can_still_learn(db: Connection, team: Iterable[str], kind: str) -> bool:
    return any(passes_from(db, agent, kind) < pass_limit(kind) for agent in team)


def trial_problem(db: Connection, agent: Any) -> str | None:
    """Why the teacher can't give this agent a trial job right now, or None."""
    working = select(jobs.c.id).where(jobs.c[ROLE_COLUMN[agent.skill]] == agent.id, jobs.c.state.not_in(FINISHED))
    if agent.status != "active":
        return "Only an active agent can get a trial job."
    if passes_from(db, agent.id, "practice") < pass_limit("practice"):
        return "It has to pass its practice cases first."
    if passes_from(db, agent.id, "trial") >= pass_limit("trial"):
        return "Its trial jobs are done. The rest of its trust has to come from normal jobs."
    if db.execute(working).first():
        return "It is still working on another job."
    return None


def next_practice(db: Connection) -> int:
    """The next unused small made-up class. Practice cases and trial jobs share them."""
    return 1 + db.execute(select(func.count()).select_from(jobs).where(jobs.c.kind.in_(LEARNING))).scalar_one()


def hire(c: Change, job_id: int, skill: str) -> str | None:
    job = get(c.db, job_id)
    team = [a for s, a in ((FINDER, job.finder_id), (CHALLENGER, job.challenger_id)) if a and s != skill]
    sizes = [len(e.body["group"]) for e in claims_of(c.db, job_id, "LOCKED") + claims_of(c.db, job_id, PASSED)]
    size = max(sizes) if sizes and skill != FINDER else len(job.students)
    ranked = rank(c.db, skill=skill, kind=job.kind, group_size=size, team=team, excluded=job.excluded, now=c.now)
    chosen = next((r for r in ranked if r.chosen), None)
    seeker = "The network" if skill == FINDER or not job.finder_id else name_of(c.db, job.finder_id)
    label = {FINDER: "Finder", CHALLENGER: "Challenger", COACH: "Coach"}[skill]
    c.log(
        "searched_for_partner",
        f"{seeker} searched for a {label}: " + (f"{chosen.name} was chosen" if chosen else "nobody suitable is free"),
        job_id,
        actor=seeker,
        skill=skill,
        candidates=[r.to_json() for r in ranked],
    )
    if chosen is None:
        if skill == FINDER and claims_of(c.db, job_id, PASSED):
            return hire(c, job_id, COACH)  # some students have a tested cause, so their lesson goes ahead
        close(c, job_id, f"No suitable {label} is free")
        return None
    state = {FINDER: "FINDING_CAUSE", CHALLENGER: "CHALLENGING", COACH: "WRITING_LESSON"}[skill]
    set_job(c, job_id, state=state, **{ROLE_COLUMN[skill]: chosen.agent_id})
    return chosen.agent_id


def open_students(db: Connection, job: Any) -> list[str]:
    """Students who still need a cause: everyone except those in a claim that already has its final result."""
    settled = {s for e in claims_of(db, job.id, PASSED) + claims_of(db, job.id, UNCLEAR) for s in e.body["group"]}
    return [s for s in job.students if s not in settled]


def ruled_out(db: Connection, job_id: int) -> list[str]:
    """Causes that were tested in this job and proven wrong. Even a failed claim teaches the network something."""
    return sorted({e.body["mistake"] for e in claims_of(db, job_id, WRONG)})


def leads(db: Connection, job_id: int) -> list[dict[str, Any]]:
    """Rivals whose predictions came true while the claim's did not. A lead still has to pass a new test."""
    share = policy()["test"]["pass_share"]
    found = []
    for e in claims_of(db, job_id, WRONG):
        rival = db.execute(select(challenges.c.rival).where(challenges.c.claim_id == e.id)).scalar()
        if rival and e.body["rival_total"] and e.body["rival_hits"] >= share * e.body["rival_total"]:
            found.append({"mistake": rival, "hits": e.body["rival_hits"], "total": e.body["rival_total"]})
    return found
