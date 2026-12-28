"""The add-only history. Each record holds the hash of the one before.

This shows tampering; it can't prevent it. Someone who can rewrite the whole database could
rebuild the chain, so signed checkpoints are also written to a file outside the database.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from sqlalchemy import Connection, func, insert, select

from foretell.db import history
from foretell.identity import Key, digest, verify

START = "0" * 64


def _fields(row: dict[str, Any]) -> dict[str, Any]:
    return {k: row[k] for k in ("number", "school_id", "at", "actor", "action", "job_id", "reason", "body", "previous")}


def add(
    db: Connection,
    *,
    school_id: str,
    at: float,
    actor: str,
    action: str,
    reason: str,
    body: dict[str, Any],
    job_id: int | None = None,
) -> dict[str, Any]:
    last = db.execute(select(history.c.number, history.c.hash).order_by(history.c.number.desc()).limit(1)).first()
    row: dict[str, Any] = {
        "number": last.number + 1 if last else 1,
        "school_id": school_id,
        "at": round(at, 3),
        "actor": actor,
        "action": action,
        "job_id": job_id,
        "reason": reason,
        "body": body,
        "previous": last.hash if last else START,
    }
    row["hash"] = digest(_fields(row))
    db.execute(insert(history).values(**row))
    return row


def problems(db: Connection) -> list[str]:
    """Every place where the chain is broken."""
    found, previous, expected = [], START, 1
    for record in db.execute(select(history).order_by(history.c.number)).mappings():
        row = dict(record)
        if row["number"] != expected:
            found.append(f"Record {expected} is missing")
        if row["previous"] != previous or digest(_fields(row)) != row["hash"]:
            found.append(f"Record {row['number']} was changed")
        previous, expected = row["hash"], row["number"] + 1
    return found


class Checkpoints:
    """Signed notes of the latest hash, kept outside the database."""

    def __init__(self, path: Path | None, key: Key) -> None:
        self._path, self._key = path, key
        self._kept: list[dict[str, Any]] = []

    def save(self, db: Connection) -> None:
        last = db.execute(select(history.c.number, history.c.hash).order_by(history.c.number.desc()).limit(1)).first()
        if last is None:
            return
        note = {"number": last.number, "hash": last.hash}
        signed = {**note, "signature": self._key.sign(note)}
        self._kept.append(signed)
        if self._path:
            with self._path.open("a", encoding="utf-8") as file:
                file.write(json.dumps(signed) + "\n")

    def _all(self) -> list[dict[str, Any]]:
        if self._path and self._path.exists():
            return [json.loads(line) for line in self._path.read_text(encoding="utf-8").splitlines() if line]
        return self._kept

    def problems(self, db: Connection) -> list[str]:
        found = []
        total = db.execute(select(func.max(history.c.number))).scalar() or 0
        for note in self._all():
            body = {"number": note["number"], "hash": note["hash"]}
            if not verify(self._key.public, body, note["signature"]):
                found.append(f"Checkpoint {note['number']} has a bad signature")
                continue
            stored = db.execute(select(history.c.hash).where(history.c.number == note["number"])).scalar()
            if note["number"] > total or stored != note["hash"]:
                found.append(f"History no longer matches checkpoint {note['number']}")
        return found
