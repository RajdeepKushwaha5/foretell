"""Finds a partner without a person choosing, and explains every yes and no."""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import asdict, dataclass
from typing import Any

from sqlalchemy import Connection, func, or_, select

from foretell.db import agents, jobs
from foretell.settings import policy
from foretell.trust import needed, trust_of

FINISHED = ("DONE", "CLOSED", "STOPPED", "WAITING_FOR_TEACHER")


@dataclass(frozen=True)
class Candidate:
    agent_id: str
    name: str
    owner_name: str
    trust: float
    busy: int
    chosen: bool
    reason: str

    def to_json(self) -> dict[str, Any]:
        return asdict(self)


def _busy(db: Connection, agent_id: str) -> int:
    mine = or_(jobs.c.finder_id == agent_id, jobs.c.challenger_id == agent_id, jobs.c.coach_id == agent_id)
    return db.execute(select(func.count()).select_from(jobs).where(mine, jobs.c.state.not_in(FINISHED))).scalar_one()


def rank(
    db: Connection,
    *,
    skill: str,
    kind: str,
    group_size: int,
    team: Collection[str],
    excluded: Collection[str],
    now: float,
) -> list[Candidate]:
    """Best first. At most one is chosen."""
    owners_on_job = {
        r.owner_id: r.name for r in db.execute(select(agents.c.owner_id, agents.c.name).where(agents.c.id.in_(team)))
    }
    floor = needed(kind, group_size)
    allowed: list[tuple[float, int, str, Any]] = []
    refused: list[Candidate] = []
    for a in db.execute(select(agents).where(agents.c.skill == skill, agents.c.status != "waiting")):
        trust, busy = trust_of(db, a.id).score, _busy(db, a.id)
        problem = _problem(a, trust, busy, floor, group_size, owners_on_job, excluded, now)
        if problem:
            refused.append(Candidate(a.id, a.name, a.owner_name, trust, busy, False, problem))
        else:
            allowed.append((-trust, busy, a.id, a))
    allowed.sort(key=lambda t: t[:3])
    ranked = []
    other = ", different owner" if team else ""
    for place, (minus_trust, busy, _, a) in enumerate(allowed):
        reason = (
            f"Highest trust ({-minus_trust}) of {len(allowed)} suitable{other}"
            if place == 0
            else f"Suitable, but trust {-minus_trust} ranks lower or it is busier"
        )
        ranked.append(Candidate(a.id, a.name, a.owner_name, -minus_trust, busy, place == 0, reason))
    return ranked + sorted(refused, key=lambda c: -c.trust)


def _problem(
    a: Any,
    trust: float,
    busy: int,
    floor: int,
    group_size: int,
    owners: dict[str, str],
    excluded: Collection[str],
    now: float,
) -> str | None:
    checks = (
        (a.status == "paused", "Paused by a person"),
        (a.status == "removed", "Key removed"),
        (a.expires_at <= now, "Its profile has expired"),
        (a.id in excluded, "Already failed or dropped out of this job"),
        (a.owner_id in owners, f"Same owner as {owners.get(a.owner_id)}"),
        (a.max_group < group_size, f"Only allowed groups up to {a.max_group}"),
        (trust < floor, f"Trust {trust}, and this job needs {floor}"),
        (busy >= policy()["limits"]["jobs_at_once"], f"Already has {busy} jobs"),
    )
    return next((reason for failed, reason in checks if failed), None)
