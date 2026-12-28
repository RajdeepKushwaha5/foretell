"""`foretell verify`: trusts nothing that was saved and works everything out again."""

from __future__ import annotations

import hashlib
from typing import Any

from sqlalchemy import func, select

from foretell import board, history, rounds
from foretell.db import challenges, entries, results, tests
from foretell.db import history as history_table
from foretell.db import jobs as job_table
from foretell.exam.mistakes import Question
from foretell.exam.scoring import PASSED, UNCLEAR, WRONG, verdict
from foretell.network import Network

CLAIM_FIELDS = ("group", "mistake", "teach_first", "evidence", "reason", "made_with")


def verify_all(net: Network) -> dict[str, Any]:
    with net.read() as db:
        problems = history.problems(db) + net.checkpoints.problems(db)
        checked = 0
        tested = select(entries).where(entries.c.kind == "claim", entries.c.tested_at.is_not(None))
        for claim in db.execute(tested).all():
            checked += 1
            problems += _check_claim(net, db, claim)
        counts = db.execute(select(func.count()).select_from(results)).scalar_one()
        records = db.execute(select(func.max(history_table.c.number))).scalar() or 0
    return {
        "ok": not problems,
        "problems": problems,
        "history_records": records,
        "claims_tested_again": checked,
        "results_counted": counts,
    }


def _check_claim(net: Network, db: Any, claim: Any) -> list[str]:
    job = db.execute(select(job_table).where(job_table.c.id == claim.job_id)).one()
    found = []
    label = f"Claim {claim.id}"
    if hashlib.sha256(net.desk.secret(board.ref(job.id)).encode()).hexdigest() != job.secret_hash:
        found.append(f"{label}: the secret number doesn't match its published hash")
    if net.desk.lock(job.class_ref, board.ref(job.id))[1] != job.students_hash:
        found.append(f"{label}: the hidden students don't match their published hash")
    challenge = db.execute(select(challenges).where(challenges.c.claim_id == claim.id)).one()
    rows = db.execute(select(tests).where(tests.c.claim_id == claim.id).order_by(tests.c.round, tests.c.number)).all()
    claims_hash, challenge_hash = _hashes(db, claim)
    for round_number in sorted({r.round for r in rows}):
        mine = [r for r in rows if r.round == round_number]
        again = net.desk.pick(
            job.class_ref,
            board.ref(job.id),
            f"{claims_hash}:{claim.id}",
            challenge_hash,
            round_number,
            claim.body["group"],
            claim.body["mistake"],
            [Question.from_json(q) for q in challenge.questions],
            rounds.asked_before(db, job.id, claim.id, round_number),
        )
        if [(i.student, i.question.to_json()) for i in again] != [(r.student, r.question) for r in mine]:
            found.append(f"{label}: the saved questions aren't the ones the rules give")
        real = net.desk.reveal(job.class_ref, board.ref(job.id), [(i.student, i.question) for i in again])
        if [a.key for a in real] != [r.answer_key for r in mine]:
            found.append(f"{label}: a saved answer was changed")
    scored = rounds.score_rows(db, claim.id, claim.author_id)
    outcome = verdict(sum(r["hit"] for r in scored), len(scored))
    if claim.status in (PASSED, UNCLEAR, WRONG) and outcome != claim.status:
        found.append(f"{label}: saved as {claim.status}, but the answers say {outcome}")
    return found


def _hashes(db: Any, claim: Any) -> tuple[str, str]:
    """Worked out from the locked claims and challenges, not read from the job."""
    from foretell.identity import digest

    batch = db.execute(
        select(entries)
        .where(
            entries.c.job_id == claim.job_id,
            entries.c.kind == "claim",
            entries.c.author_id == claim.author_id,
            entries.c.made_at == claim.made_at,
        )
        .order_by(entries.c.id)
    ).all()
    locked = [[e.id, {k: e.body[k] for k in CLAIM_FIELDS}] for e in batch]
    ids = [e.id for e in batch]
    rows = db.execute(select(challenges).where(challenges.c.claim_id.in_(ids)).order_by(challenges.c.claim_id)).all()
    return digest(locked), digest([[r.claim_id, r.rival, r.questions] for r in rows])
