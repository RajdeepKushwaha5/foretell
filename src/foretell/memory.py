"""The shared classroom memory. Only claims that passed a prediction test can be used."""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any

from sqlalchemy import Connection, insert, select, update

from foretell.db import agents, entries, sources
from foretell.db import jobs as job_table
from foretell.errors import Refused
from foretell.exam.mistakes import LIBRARY, Question
from foretell.network import Change, Network
from foretell.settings import policy, topics, unlocks

_WORDS = {
    "add_unlike": ("adding", "addition", "add", "different"),
    "equivalent": ("equivalent", "equal"),
    "add_like": ("same",),
    "simplify": ("simplify", "simplifying"),
    "compare": ("compare", "bigger"),
    "multiply": ("multiply", "multiplying", "multiplication"),
    "divide": ("divide", "dividing", "division"),
    "subtract": ("subtract", "subtracting", "subtraction"),
    "mixed": ("mixed",),
    "times_facts": ("times", "tables"),
    "lcm": ("multiple", "lcm"),
}


def status_now(row: Any, now: float) -> str:
    """A passed claim gets old, because students learn."""
    limit = policy()["classroom"]["old_after_days"] * 86400
    if row.kind == "claim" and row.status == "PASSED" and row.tested_at and now - row.tested_at > limit:
        return "OLD"
    return str(row.status)


def as_json(db: Connection, rows: Sequence[Any], now: float) -> list[dict[str, Any]]:
    """Reads names, classes and sources once for all rows, not once per row."""
    ids = [r.id for r in rows]
    authors = select(agents.c.id, agents.c.name).where(agents.c.id.in_({r.author_id for r in rows}))
    names = {r.id: r.name for r in db.execute(authors)}
    rooms = select(job_table.c.id, job_table.c.class_ref).where(job_table.c.id.in_({r.job_id for r in rows}))
    classes = {r.id: r.class_ref for r in db.execute(rooms)}
    linked: dict[int, list[str]] = {i: [] for i in ids}
    for link in db.execute(select(sources).where(sources.c.entry_id.in_(ids)).order_by(sources.c.source)):
        linked[link.entry_id].append(link.source)
    return [
        {
            "id": r.id,
            "job_id": r.job_id,
            "kind": r.kind,
            "class_ref": classes[r.job_id],
            "status": status_now(r, now),
            "topic": r.topic,
            "topic_name": topics()[r.topic].name,
            "author": names.get(r.author_id, "Network"),
            "made_at": r.made_at,
            "body": r.body,
            "sources": linked[r.id],
        }
        for r in rows
    ]


def needed_topics(topic: str) -> set[str]:
    """A topic and everything it depends on."""
    found, todo = set(), [topic]
    while todo:
        current = todo.pop()
        if current not in found:
            found.add(current)
            todo.extend(topics()[current].needs)
    return found


def search(
    net: Network, topic: str = "", words: str = "", *, passed_only: bool = False, limit: int = 100
) -> list[dict[str, Any]]:
    """Follows the topic map: asking about a topic also checks what it depends on."""
    if topic and topic not in topics():
        raise Refused("NOT_FOUND", "Unknown topic.")
    with net.read() as db:
        now = net._now(db)
        query = select(entries).where(entries.c.school_id == net.school_id).order_by(entries.c.id.desc())
        if topic:
            query = query.where(entries.c.topic.in_(needed_topics(topic)))
        if passed_only:
            query = query.where(entries.c.status.in_(("PASSED", "APPROVED")))
        found = as_json(db, db.execute(query.limit(500)).all(), now)
    if passed_only:
        found = [_for_agents(e) for e in found if e["status"] in ("PASSED", "APPROVED")]
    wanted = words.casefold().split()
    return [e for e in found if all(w in f"{e['topic_name']} {e['body']}".casefold() for w in wanted)][:limit]


def _for_agents(entry: dict[str, Any]) -> dict[str, Any]:
    """Agents get the finding and its score, not which students it is about."""
    hidden = {"group", "confirmed", "evidence"}
    body = {k: v for k, v in entry["body"].items() if k not in hidden}
    return {**entry, "body": body, "sources": [s for s in entry["sources"] if not s.startswith("ans_")]}


_CLASS_NAME = re.compile(r"\b(class[- ]?\d+[a-z]?|\d+[a-z])\b")


def _plain(class_ref: str) -> str:
    """'Class 2', 'class-2' and '2' are the same class."""
    return re.sub(r"class|[- ]", "", class_ref.casefold())


def _students(count: int) -> str:
    return f"{count} student{'' if count == 1 else 's'}"


def _finding(e: dict[str, Any]) -> str:
    who = f"Class {_plain(e['class_ref']).upper()}, {_students(len(e['body']['confirmed']))}"
    return (
        f"{who}: {LIBRARY[e['body']['mistake']].name.lower()}. Teach {e['topic_name'].lower()} first "
        f"({e['body']['hits']} of {e['body']['total']} predictions came true)."
    )


def ask(net: Network, question: str) -> dict[str, Any]:
    """Answers only from claims that passed, and always shows the sources."""
    asked = set(re.findall(r"[a-z]+", question.casefold()))
    topic = max(_WORDS, key=lambda t: len(asked & set(_WORDS[t])))
    if not asked & set(_WORDS[topic]):
        topic = ""
    named = _CLASS_NAME.search(question.casefold())
    claims = [
        e
        for e in search(net, topic)
        if e["kind"] == "claim"
        and e["status"] == "PASSED"
        and (named is None or _plain(named[0]) == _plain(e["class_ref"]))
    ]
    if not claims:
        return {"known": False, "answer": "The memory doesn't know yet.", "topic": topic, "sources": []}
    newest: dict[tuple[str, str, str], dict[str, Any]] = {}
    for claim in claims:
        newest.setdefault((claim["class_ref"], claim["topic"], claim["body"]["mistake"]), claim)
    parts = [_finding(e) for e in sorted(newest.values(), key=lambda e: -len(e["body"]["confirmed"]))]
    return {"known": True, "answer": " ".join(parts), "topic": topic, "sources": [e["id"] for e in newest.values()]}


def trace(net: Network, entry_id: int) -> dict[str, Any]:
    """Follows an entry back to the students' answers."""
    with net.read() as db:
        now, seen, todo, found = net._now(db), set(), [entry_id], []
        while todo:
            current = todo.pop(0)
            row = db.execute(select(entries).where(entries.c.id == current)).first()
            if row is None or current in seen:
                continue
            seen.add(current)
            item = as_json(db, [row], now)[0]
            found.append(item)
            todo.extend(int(s.removeprefix("entry_")) for s in item["sources"] if s.startswith("entry_"))
    if not found:
        raise Refused("NOT_FOUND")
    return {"chain": found}


def add_lesson(
    c: Change,
    job: Any,
    claim: Any,
    author: str,
    signature: str,
    note: str,
    practice: Sequence[tuple[Question, str]],
    made_with: str,
) -> int:
    body = {
        "mistake": claim.body["mistake"],
        "note": note,
        "made_with": made_with,
        "students": claim.body["confirmed"],
        "practice": [{"question": q.text, "answer": a} for q, a in practice],
    }
    row = c.db.execute(
        insert(entries).values(
            school_id=job.school_id,
            job_id=job.id,
            kind="lesson",
            status="WAITING",
            topic=claim.topic,
            body=body,
            author_id=author,
            signature=signature,
            made_at=c.now,
        )
    )
    lesson_id = int(row.inserted_primary_key[0])  # type: ignore[index]
    c.db.execute(insert(sources).values(entry_id=lesson_id, source=f"entry_{claim.id}"))
    return lesson_id


def add_plan(c: Change, job: Any, claims: Sequence[Any]) -> None:
    """Students who need a topic x (1 + topics it unlocks). Worked out by code from passed claims."""
    steps = sorted(
        (
            {
                "topic": e.topic,
                "name": topics()[e.topic].name,
                "students": len(e.body["confirmed"]),
                "unlocks": len(unlocks(e.topic)),
                "score": len(e.body["confirmed"]) * (1 + len(unlocks(e.topic))),
            }
            for e in claims
        ),
        key=lambda s: -s["score"],
    )
    first = steps[0]
    summary = (
        f"Teach {first['name'].lower()} first. It is what's blocking {first['students']} of the "
        f"{len(job.students)} students failing {topics()[job.topic].name.lower()}."
    )
    rest = sum(s["students"] for s in steps[1:])
    if rest:
        summary += f" Another {rest} {'needs' if rest == 1 else 'need'} a different fix."
    untested = len(job.students) - first["students"] - rest
    if untested:
        summary += f" For {untested} there is no confirmed cause yet."
    row = c.db.execute(
        insert(entries).values(
            school_id=job.school_id,
            job_id=job.id,
            kind="plan",
            status="WAITING",
            topic=first["topic"],
            body={"summary": summary, "steps": steps},
            author_id="network",
            made_at=c.now,
        )
    )
    plan_id = int(row.inserted_primary_key[0])  # type: ignore[index]
    c.db.execute(insert(sources), [{"entry_id": plan_id, "source": f"entry_{e.id}"} for e in claims])


def recall(net: Network, entry_id: int, reason: str, who: str = "Teacher") -> list[int]:
    """Takes a claim back and flags everything built on it."""
    with net.change(who, even_if_stopped=True) as c:
        row = c.db.execute(select(entries).where(entries.c.id == entry_id)).first()
        if row is None:
            raise Refused("NOT_FOUND")
        if row.kind != "claim" or row.status != "PASSED":
            raise Refused("WRONG_STEP", "Only a claim that passed can be recalled.")
        c.db.execute(update(entries).where(entries.c.id == entry_id).values(status="RECALLED"))
        flagged: list[int] = []
        todo = [entry_id]
        while todo:
            built_on = c.db.execute(
                select(sources.c.entry_id).where(sources.c.source == f"entry_{todo.pop()}")
            ).scalars()
            fresh = [i for i in built_on if i not in flagged]
            flagged += fresh
            todo += fresh
        if flagged:
            c.db.execute(update(entries).where(entries.c.id.in_(flagged)).values(status="FLAGGED"))
        c.log("recalled", reason[:300] or "No reason given", row.job_id, claim_id=entry_id, flagged=sorted(flagged))
    return sorted(flagged)
