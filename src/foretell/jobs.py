"""Moves a job through its steps. Agents do the thinking; this code keeps the order fair.

FINDING_CAUSE -> NEEDS_CHALLENGER -> CHALLENGING -> PREDICTING -> NEEDS_COACH
-> WRITING_LESSON -> WAITING_FOR_TEACHER -> DONE.  Any active state can become STOPPED or CLOSED.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from sqlalchemy import Connection, insert, select, update

from foretell import memory
from foretell.board import (
    LEARNING,
    ROLE_COLUMN,
    can_still_learn,
    claims_of,
    close,
    get,
    hire,
    leads,
    name_of,
    open_students,
    ref,
    ruled_out,
    score_agent,
    set_job,
)
from foretell.db import challenges, entries, jobs, predictions, sources
from foretell.discovery import FINISHED
from foretell.errors import Refused
from foretell.exam.mistakes import LIBRARY, Question, read_answer
from foretell.exam.scoring import PASSED, WRONG, check_challenge, check_practice
from foretell.identity import digest
from foretell.network import CHALLENGER, COACH, FINDER, Change, Network
from foretell.rounds import everyone_predicted, make_tests, questions_waiting, reveal, silent_predictor
from foretell.settings import policy, policy_hash, topics

_log = logging.getLogger(__name__)
MAX_CLAIMS = 8
MAX_REPLACEMENTS = 2


# ---- teacher actions -------------------------------------------------------------------


def open_job(
    net: Network,
    class_ref: str,
    topic: str,
    *,
    who: str = "Teacher",
    kind: str = "real",
    team: dict[str, str] | None = None,
) -> int:
    """Opens a job and lets the ranking pick a Finder. `team` is only for practice cases and trial jobs."""
    if topic not in topics():
        raise Refused("NOT_FOUND", "Unknown topic.")
    try:
        students = net.desk.failing(class_ref, topic)
    except KeyError:
        raise Refused("NOT_FOUND", "Unknown class.") from None
    with net.change(who) as c:
        row = c.db.execute(
            insert(jobs).values(
                school_id=net.school_id,
                class_ref=class_ref,
                topic=topic,
                kind=kind,
                state="FINDING_CAUSE",
                round=1,
                students=students,
                secret_hash="",
                students_hash="",
                excluded=[],
                replacements=0,
                note="",
                policy_hash=policy_hash(),
                opened_at=c.now,
                step_since=c.now,
            )
        )
        job_id = int(row.inserted_primary_key[0])  # type: ignore[index]
        secret_hash, students_hash = net.desk.lock(class_ref, ref(job_id))
        set_job(c, job_id, secret_hash=secret_hash, students_hash=students_hash)
        c.log(
            "job_opened",
            f"Why is class {class_ref} failing {topics()[topic].name.lower()}?",
            job_id,
            failing=len(students),
            secret_hash=secret_hash,
            students_hash=students_hash,
            kind=kind,
        )
        if not students:
            close(c, job_id, "No clear problem found: nobody is failing this topic")
        elif team:
            _use_given_team(c, job_id, kind, team)
        else:
            hire(c, job_id, FINDER)
    return job_id


def _use_given_team(c: Change, job_id: int, kind: str, team: dict[str, str]) -> None:
    if not can_still_learn(c.db, team.values(), kind):
        raise Refused("NOT_ALLOWED", f"Nobody on this team can earn more trust from {kind} jobs.")
    set_job(c, job_id, **{ROLE_COLUMN[skill]: agent for skill, agent in team.items()})


def approve(net: Network, job_id: int, who: str = "Teacher") -> None:
    with net.change(who) as c:
        _need(get(c.db, job_id), "WAITING_FOR_TEACHER")
        c.db.execute(
            update(entries).where(entries.c.job_id == job_id, entries.c.status == "WAITING").values(status="APPROVED")
        )
        set_job(c, job_id, state="DONE")
        c.log("approved", "The teacher approved the lesson plan", job_id)
        net.checkpoints.save(c.db)


def reject(net: Network, job_id: int, reason: str, who: str = "Teacher") -> None:
    with net.change(who) as c:
        job = get(c.db, job_id)
        _need(job, "WAITING_FOR_TEACHER")
        c.db.execute(
            update(entries).where(entries.c.job_id == job_id, entries.c.status == "WAITING").values(status="REJECTED")
        )
        c.log("rejected", reason[:300] or "No reason given", job_id)
        if job.replacements >= MAX_REPLACEMENTS:
            close(c, job_id, "Closed after the teacher rejected it again")
        else:
            set_job(c, job_id, state="WRITING_LESSON", replacements=job.replacements + 1, note=reason[:300])


def stop_job(net: Network, job_id: int, who: str = "Teacher") -> None:
    with net.change(who, even_if_stopped=True) as c:
        if get(c.db, job_id).state in ("DONE", "CLOSED", "STOPPED"):
            raise Refused("WRONG_STEP")
        set_job(c, job_id, state="STOPPED")
        c.log("job_stopped", "A person stopped this job. Nothing more can be saved to it", job_id)


# ---- agent actions ---------------------------------------------------------------------


def act(net: Network, sender: Any, action: str, job_id: Any, body: dict[str, Any], signature: str) -> dict[str, Any]:
    if action == "next_work":
        return {"work": _next_work(net, sender)}
    steps: dict[str, Callable[..., dict[str, Any]]] = {
        "read_answers": _read_answers,
        "hire": _hire_step,
        "submit_claims": _submit_claims,
        "submit_challenges": _submit_challenges,
        "submit_predictions": _submit_predictions,
        "submit_lessons": _submit_lessons,
    }
    with net.change(sender.name) as c:
        job = get(c.db, job_id)
        if getattr(job, ROLE_COLUMN[sender.skill]) != sender.id:
            raise Refused("NOT_ALLOWED", "This agent isn't on this job.")
        try:
            return steps[action](net, c, job, sender, body, signature)
        except (KeyError, TypeError, ValueError, AttributeError) as problem:
            _log.info("%s from %s refused: %r", action, sender.name, problem)
            raise Refused("BAD_FORM", _short(problem)) from problem


def _short(problem: Exception) -> str:
    return str(problem)[:120] if isinstance(problem, ValueError) else ""


def _need(job: Any, *states: str) -> None:
    if job.state not in states:
        raise Refused("NETWORK_STOPPED" if job.state == "STOPPED" else "WRONG_STEP")


def _next_work(net: Network, sender: Any) -> dict[str, Any] | None:
    with net.read() as db:
        mine = (
            select(jobs)
            .where(jobs.c[ROLE_COLUMN[sender.skill]] == sender.id, jobs.c.state.not_in(FINISHED))
            .order_by(jobs.c.id)
        )
        for job in db.execute(mine):
            work = _work(db, job, sender)
            if work:
                return {"job_id": job.id, "topic": job.topic, "note": job.note, **work}
    return None


def _work(db: Connection, job: Any, sender: Any) -> dict[str, Any] | None:
    if sender.skill == FINDER:
        if job.state == "FINDING_CAUSE":
            return {"step": "find_cause", "ruled_out": ruled_out(db, job.id), "leads": leads(db, job.id)}
        if job.state in ("NEEDS_CHALLENGER", "NEEDS_COACH"):
            return {"step": "hire", "skill": CHALLENGER if job.state == "NEEDS_CHALLENGER" else COACH}
    if sender.skill == CHALLENGER and job.state == "CHALLENGING":
        return {"step": "challenge", "claims": [_claim_for_agent(e) for e in claims_of(db, job.id, "LOCKED")]}
    if sender.skill == COACH and job.state == "WRITING_LESSON":
        claims = claims_of(db, job.id, PASSED)
        return {
            "step": "write_lessons",
            "claims": [
                {
                    "claim_id": e.id,
                    "mistake": e.body["mistake"],
                    "teach_first": e.body["teach_first"],
                    "students": len(e.body["confirmed"]),
                }
                for e in claims
            ],
        }
    if job.state == "PREDICTING" and sender.skill != COACH:
        waiting = questions_waiting(db, job, sender)
        return {"step": "predict", "round": job.round, "claims": waiting} if waiting else None
    return None


def _claim_for_agent(e: Any) -> dict[str, Any]:
    return {"claim_id": e.id, "mistake": e.body["mistake"], "group": e.body["group"], "reason": e.body["reason"]}


def _read_answers(net: Network, c: Change, job: Any, sender: Any, body: dict[str, Any], _: str) -> dict[str, Any]:
    students = open_students(c.db, job) if sender.skill == FINDER else job.students
    answers = net.desk.past_answers(job.class_ref, students)
    c.log("read_answers", f"{sender.name} read {len(answers)} past answers from {len(students)} students", job.id)
    return {
        "answers": [
            {
                "id": a.id,
                "student": a.student,
                "question": a.question.to_json(),
                "text": a.question.text,
                "answer": a.answer.text,
            }
            for a in answers
        ]
    }


def _hire_step(net: Network, c: Change, job: Any, sender: Any, body: dict[str, Any], _: str) -> dict[str, Any]:
    skill = {"NEEDS_CHALLENGER": CHALLENGER, "NEEDS_COACH": COACH}.get(job.state)
    if skill is None or body.get("skill") != skill:
        raise Refused("WRONG_STEP")
    given = getattr(job, ROLE_COLUMN[skill])
    if job.kind in LEARNING and given:
        set_job(c, job.id, state="CHALLENGING" if skill == CHALLENGER else "WRITING_LESSON")
        return {"hired": given}
    return {"hired": hire(c, job.id, skill)}


def _submit_claims(
    net: Network, c: Change, job: Any, sender: Any, body: dict[str, Any], signature: str
) -> dict[str, Any]:
    if job.state in ("NEEDS_CHALLENGER", "CHALLENGING", "PREDICTING"):
        raise Refused("GROUP_LOCKED")
    _need(job, "FINDING_CAUSE")
    students = open_students(c.db, job)
    known = {a.id: a.student for a in net.desk.past_answers(job.class_ref, students)}
    claims = [_clean_claim(raw, set(students), known) for raw in body["claims"]]
    everyone = [s for claim in claims for s in claim["group"]]
    if len(claims) > MAX_CLAIMS or len(everyone) != len(set(everyone)):
        raise ValueError("A student can be in only one group")
    if {claim["mistake"] for claim in claims} & set(ruled_out(c.db, job.id)):
        raise ValueError("That cause was already tested in this job and was wrong")
    if not claims:
        c.log("does_not_know", f"{sender.name} says it doesn't know. That costs nothing", job.id)
        _finish_search(c, job, "The Finder found no cause it could support")
        return {"locked": []}
    ids = []
    for claim in claims:
        row = c.db.execute(
            insert(entries).values(
                school_id=net.school_id,
                job_id=job.id,
                kind="claim",
                status="LOCKED",
                topic=claim["teach_first"],
                body=claim,
                author_id=sender.id,
                signature=signature,
                made_at=c.now,
            )
        )
        claim_id = int(row.inserted_primary_key[0])  # type: ignore[index]
        c.db.execute(insert(sources), [{"entry_id": claim_id, "source": s} for s in claim["evidence"]])
        ids.append(claim_id)
        c.log(
            "claim_locked",
            f"{sender.name} claims {len(claim['group'])} students share one cause: "
            f"{LIBRARY[claim['mistake']].name.lower()}",
            job.id,
            claim_id=claim_id,
            **claim,
        )
    set_job(
        c,
        job.id,
        state="NEEDS_CHALLENGER",
        round=1,
        claims_hash=digest([[i, cl] for i, cl in zip(ids, claims, strict=True)]),
    )
    return {"locked": ids}


def _clean_claim(raw: dict[str, Any], students: set[str], known: dict[str, str]) -> dict[str, Any]:
    group, evidence = sorted(set(raw["group"])), sorted(set(raw["evidence"]))
    if not group or not set(group) <= students:
        raise ValueError("The group must contain students from this job")
    if raw["mistake"] not in LIBRARY or raw["teach_first"] not in topics():
        raise ValueError("Unknown mistake or topic")
    if not evidence or not all(known.get(e) in group for e in evidence):
        raise ValueError("Evidence must be real answers from this group")
    return {
        "group": group,
        "mistake": raw["mistake"],
        "teach_first": raw["teach_first"],
        "evidence": evidence,
        "reason": str(raw["reason"])[:400],
        "made_with": str(raw.get("made_with", "Rules"))[:60],
    }


def _submit_challenges(net: Network, c: Change, job: Any, sender: Any, body: dict[str, Any], _: str) -> dict[str, Any]:
    _need(job, "CHALLENGING")
    claims = {e.id: e for e in claims_of(c.db, job.id, "LOCKED")}
    given = {raw["claim_id"]: raw for raw in body["challenges"]}
    if set(given) != set(claims) or len(body["challenges"]) != len(claims):
        raise ValueError("Every claim needs exactly one challenge")
    locked, all_good, serious = [], True, False
    for claim_id, claim in claims.items():
        raw = given[claim_id]
        rival, questions = raw["rival"], [Question.from_json(q) for q in raw["questions"][:12]]
        if rival is not None and rival not in LIBRARY:
            raise ValueError("Unknown rival")
        answers = net.desk.past_answers(job.class_ref, claim.body["group"])
        check = check_challenge(answers, claim.body["mistake"], rival, questions)
        all_good, serious = all_good and check.ok, serious or rival is not None
        c.db.execute(
            insert(challenges).values(
                claim_id=claim_id,
                job_id=job.id,
                agent_id=sender.id,
                rival=rival,
                reason=str(raw["reason"])[:400],
                questions=[q.to_json() for q in questions],
                ok=int(check.ok),
                check_note=check.reason,
                made_with=str(raw.get("made_with", "Rules"))[:60],
            )
        )
        locked.append([claim_id, rival, [q.to_json() for q in questions]])
        c.log(
            "challenge_locked",
            f"{sender.name}: "
            + (f"it could also be this: {LIBRARY[rival].name.lower()}" if rival else "no other serious explanation"),
            job.id,
            claim_id=claim_id,
            rival=rival,
            check=check.reason,
            ok=check.ok,
        )
    score_agent(c, job, sender.id, None if all_good and not serious else all_good, "Its challenge was checked by code")
    challenge_hash = digest(locked)
    set_job(c, job.id, state="PREDICTING", challenge_hash=challenge_hash)
    make_tests(net, c, get(c.db, job.id), list(claims.values()))
    return {"locked": True}


def _submit_predictions(net: Network, c: Change, job: Any, sender: Any, body: dict[str, Any], _: str) -> dict[str, Any]:
    if job.state != "PREDICTING" or body["round"] != job.round:
        raise Refused("TOO_LATE" if job.state in ("NEEDS_COACH", "WRITING_LESSON", *FINISHED) else "WRONG_STEP")
    waiting = {str(w["claim_id"]): w for w in questions_waiting(c.db, job, sender)}
    if not waiting or set(body["answers"]) != set(waiting):
        raise ValueError("Predictions are needed for every waiting claim, once")
    for claim_id, work in waiting.items():
        texts = body["answers"][claim_id]
        if len(texts) != len(work["questions"]):
            raise ValueError("Every question needs a prediction")
        rows = []
        for n, (item, text) in enumerate(zip(work["questions"], texts, strict=True)):
            answer = read_answer(Question.from_json(item["question"]), text)
            rows.append(
                {
                    "claim_id": int(claim_id),
                    "round": job.round,
                    "number": n,
                    "agent_id": sender.id,
                    "job_id": job.id,
                    "answer_text": answer.text,
                    "answer_key": answer.key,
                }
            )
        c.db.execute(insert(predictions), rows)
        c.log(
            "predictions_locked",
            f"{sender.name} signed {len(rows)} exact predictions before any answer existed",
            job.id,
            claim_id=int(claim_id),
            round=job.round,
            hash=digest([r["answer_key"] for r in rows]),
        )
    if everyone_predicted(c.db, job) and reveal(net, c, job):
        _after_test(c, job)
    return {"locked": True}


def _after_test(c: Change, job: Any) -> None:
    statuses = [
        e.status
        for e in c.db.execute(
            select(entries).where(
                entries.c.job_id == job.id, entries.c.kind == "claim", entries.c.author_id == job.finder_id
            )
        )
    ]
    wrong, passed = statuses.count(WRONG), statuses.count(PASSED)
    if wrong or passed:
        score_agent(
            c,
            job,
            job.finder_id,
            not wrong,
            f"{passed} claims passed and {wrong} were wrong" if wrong else "Its predictions came true",
        )
    if wrong and job.kind == "real" and job.replacements < MAX_REPLACEMENTS:
        # Claims that passed are kept. Only the other students get a new Finder.
        _replace(c, job, FINDER, f"{name_of(c.db, job.finder_id)}'s claim was wrong")
    else:
        _finish_search(c, job, "No claim passed its test")


def _finish_search(c: Change, job: Any, note: str) -> None:
    """Goes on to the lesson if any claim passed. Otherwise the job ends honestly without one."""
    if claims_of(c.db, job.id, PASSED):
        set_job(c, job.id, state="NEEDS_COACH")
    else:
        close(c, job.id, note)


def _submit_lessons(
    net: Network, c: Change, job: Any, sender: Any, body: dict[str, Any], signature: str
) -> dict[str, Any]:
    _need(job, "WRITING_LESSON")
    claims = {e.id: e for e in claims_of(c.db, job.id, PASSED)}
    lessons = {raw["claim_id"]: raw for raw in body["lessons"]}
    if set(lessons) - set(claims):
        raise Refused("NOT_PASSED")
    if set(lessons) != set(claims):
        raise ValueError("Every passed claim needs one lesson")
    checked = []
    for claim_id, raw in lessons.items():
        practice = [(Question.from_json(q), str(a)[:40]) for q, a in raw["practice"][:20]]
        check = check_practice(claims[claim_id].body["mistake"], practice)
        c.log(
            "lesson_checked",
            f"{sender.name}: {check.reason}",
            job.id,
            actor="Exam Desk",
            claim_id=claim_id,
            ok=check.ok,
        )
        if not check.ok:
            score_agent(c, job, sender.id, False, check.reason)
            _replace(c, job, COACH, f"{sender.name}'s lesson failed the check")
            return {"accepted": False, "reason": check.reason}
        checked.append((claims[claim_id], str(raw["note"])[:800], practice, str(raw.get("made_with", "Rules"))[:60]))
    for claim, note, practice, made_with in checked:
        memory.add_lesson(c, job, claim, sender.id, signature, note, practice, made_with)
    memory.add_plan(c, job, [claim for claim, *_ in checked])
    score_agent(c, job, sender.id, True, "Every practice question passed the check")
    done = job.kind in LEARNING
    set_job(c, job.id, state="DONE" if done else "WAITING_FOR_TEACHER")
    c.log(
        "lesson_ready",
        f"The {job.kind} job is finished" if done else "The lesson plan is waiting for the teacher",
        job.id,
        actor="Network",
    )
    net.checkpoints.save(c.db)
    return {"accepted": True}


# ---- when things go wrong ----------------------------------------------------------------


def _replace(c: Change, job: Any, skill: str, why: str) -> None:
    column = ROLE_COLUMN[skill]
    old = getattr(job, column)
    c.log("replacing_agent", f"{why}. Looking for a replacement", job.id, actor="Network", dropped=old)
    changes: dict[str, Any] = {column: None, "excluded": [*job.excluded, old], "replacements": job.replacements + 1}
    if skill == FINDER:  # a new Finder starts again, so the old team and unfinished claims go too
        changes |= {"challenger_id": None, "round": 1}
    set_job(c, job.id, **changes)
    if job.replacements >= MAX_REPLACEMENTS:
        if skill == FINDER and claims_of(c.db, job.id, PASSED):
            hire(c, job.id, COACH)
        else:
            close(c, job.id, "Too many agents failed on this job")
    elif skill == COACH:
        set_job(c, job.id, state="NEEDS_COACH")
    else:
        hire(c, job.id, skill)


def drop_agent(net: Network, c: Change, agent: str, why: str) -> None:
    """Takes an agent off its unfinished jobs. Used for pause, removal and timeouts."""
    for skill, column in ROLE_COLUMN.items():
        for job in c.db.execute(select(jobs).where(jobs.c[column] == agent, jobs.c.state.not_in(FINISHED))).all():
            if job.kind in LEARNING:
                close(c, job.id, why)
                continue
            if skill == COACH:
                _replace(c, job, COACH, why)
                continue
            if skill == FINDER and job.state in ("NEEDS_COACH", "WRITING_LESSON"):
                if job.state == "NEEDS_COACH":
                    hire(c, job.id, COACH)  # its claims are tested, so the network finds the Coach itself
                continue
            if skill == CHALLENGER and job.state not in ("CHALLENGING", "PREDICTING"):
                continue  # its part is already finished
            c.db.execute(
                update(entries).where(entries.c.job_id == job.id, entries.c.status == "LOCKED").values(status="DROPPED")
            )
            if skill == CHALLENGER:
                # The questions may already be known, so the claim starts again with a fresh lock.
                c.log("replacing_agent", f"{why}. The claim starts again", job.id, actor="Network", dropped=agent)
                set_job(
                    c,
                    job.id,
                    state="FINDING_CAUSE",
                    challenger_id=None,
                    excluded=[*job.excluded, agent],
                    round=1,
                    replacements=job.replacements + 1,
                )
            else:
                _replace(c, job, FINDER, why)


def check_timeouts(net: Network, *, ai: bool = False) -> int:
    """Replaces agents that went silent."""
    limit = policy()["limits"]["step_timeout_ai_seconds" if ai else "step_timeout_seconds"]
    waiting_on = {
        "FINDING_CAUSE": "finder_id",
        "NEEDS_CHALLENGER": "finder_id",
        "NEEDS_COACH": "finder_id",
        "CHALLENGING": "challenger_id",
        "WRITING_LESSON": "coach_id",
    }
    dropped = 0
    with net.change("Network") as c:
        late = c.db.execute(select(jobs).where(jobs.c.state.not_in(FINISHED), jobs.c.step_since < c.now - limit)).all()
        for job in late:
            silent = getattr(job, waiting_on[job.state]) if job.state in waiting_on else silent_predictor(c.db, job)
            if silent:
                drop_agent(net, c, silent, f"{name_of(c.db, silent)} went silent")
                dropped += 1
    return dropped
