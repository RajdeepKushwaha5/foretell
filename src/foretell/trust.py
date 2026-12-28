"""Trust is always counted from results. Nothing can set a score directly.

Reviews are never read here. Failures are shared by all agents of one owner,
so opening a new account doesn't wipe the slate.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import Connection, func, select

from foretell.db import agents, results, reviews
from foretell.settings import policy


@dataclass(frozen=True)
class Trust:
    score: float
    passes: int
    failures: int


def formula(passes: int, failures: int) -> float:
    rules = policy()["trust"]
    score = 100 * passes / (passes + rules["failure_weight"] * failures + rules["start_weight"])
    return round(float(score), 1)


def trust_of(db: Connection, agent_id: str) -> Trust:
    agent = db.execute(select(agents.c.owner_id, agents.c.skill).where(agents.c.id == agent_id)).one()
    passes = db.execute(
        select(func.count())
        .select_from(results)
        .where(
            results.c.agent_id == agent_id,
            results.c.skill == agent.skill,
            results.c.passed == 1,
            results.c.overturned == 0,
        )
    ).scalar_one()
    failures = db.execute(
        select(func.count())
        .select_from(results)
        .where(
            results.c.owner_id == agent.owner_id,
            results.c.skill == agent.skill,
            results.c.passed == 0,
            results.c.overturned == 0,
        )
    ).scalar_one()
    return Trust(formula(passes, failures), passes, failures)


def needed(kind: str, group_size: int) -> int:
    if kind != "real":
        return 0
    rules = policy()["trust"]
    return int(rules["small_job_trust"] if group_size <= rules["small_group"] else rules["normal_job_trust"])


def ordinary_stars(db: Connection, agent_id: str) -> float | None:
    """What a normal star-rating site would show. For comparison in the fake review attack only."""
    average = db.execute(select(func.avg(reviews.c.stars)).where(reviews.c.target_id == agent_id)).scalar()
    return round(float(average), 2) if average is not None else None
