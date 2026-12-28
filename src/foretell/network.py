"""The front door. Every agent message is checked here before anything else happens.

Every change goes through `change()`: one transaction that checks the stop button,
saves the change and writes history. If any part fails, nothing is saved.
"""

from __future__ import annotations

import math
import secrets
import threading
import time
import unicodedata
from collections import defaultdict, deque
from collections.abc import Callable, Iterator
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from sqlalchemy import Connection, delete, func, insert, select, text, update
from sqlalchemy.exc import IntegrityError

from foretell import history
from foretell.db import agents, connect, controls, results, reviews, used_numbers
from foretell.errors import Refused
from foretell.exam.desk import ExamDesk
from foretell.identity import Key, agent_id, canonical, owner_id, verify
from foretell.settings import policy

FINDER, CHALLENGER, COACH = "diagnose.fractions", "challenge.fractions", "coach.fractions"
_EVERYONE = ("next_work", "search_memory", "leave_review")
ALLOWED: dict[str, tuple[str, ...]] = {
    FINDER: ("read_answers", "submit_claims", "hire", "submit_predictions"),
    CHALLENGER: ("read_answers", "submit_challenges", "submit_predictions"),
    COACH: ("submit_lessons",),
}
_MESSAGE_KEYS = {"agent_id", "job_id", "action", "body", "one_time_number", "time", "signature"}
_CARD_KEYS = {"name", "owner_name", "public_key", "skill", "permissions", "max_group", "expires_at"}


@dataclass
class Change:
    """An open transaction. `log` adds a history record that is saved with it."""

    db: Connection
    now: float
    school_id: str
    actor: str
    records: list[dict[str, Any]] = field(default_factory=list)

    def log(
        self, action: str, reason: str, job_id: int | None = None, /, *, actor: str | None = None, **body: Any
    ) -> None:
        self.records.append(
            history.add(
                self.db,
                school_id=self.school_id,
                at=self.now,
                actor=actor or self.actor,
                action=action,
                reason=reason,
                body=body,
                job_id=job_id,
            )
        )


class Network:
    def __init__(
        self,
        url: str = "sqlite://",
        *,
        desk: ExamDesk | None = None,
        key: Key | None = None,
        checkpoint_file: Path | None = None,
        clock: Callable[[], float] = time.time,
        school_id: str = "school_1",
    ) -> None:
        self.engine = connect(url)
        self.desk = desk or ExamDesk(secrets.token_hex(32))
        self.checkpoints = history.Checkpoints(checkpoint_file, key or Key())
        self.school_id = school_id
        self._clock = clock
        self._recent: dict[str, deque[float]] = defaultdict(deque)
        self._postgres = self.engine.dialect.name == "postgresql"
        # SQLite shares one connection between threads. PostgreSQL has its own locks and lets readers work side by side.
        self._lock: Any = nullcontext() if self._postgres else threading.RLock()

    # ---- saving and time -------------------------------------------------------------

    def _now(self, db: Connection) -> float:
        offset = db.execute(select(controls.c.value).where(controls.c.name == "clock_offset")).scalar()
        return self._clock() + float(offset or 0)

    @contextmanager
    def change(self, actor: str, *, even_if_stopped: bool = False) -> Iterator[Change]:
        with self._lock, self.engine.begin() as db:
            if self._postgres:
                db.execute(text("SELECT pg_advisory_xact_lock(4242)"))  # one writer of history at a time
            if not even_if_stopped and self.stopped(db):
                raise Refused("NETWORK_STOPPED")
            yield Change(db, self._now(db), self.school_id, actor)

    @contextmanager
    def read(self) -> Iterator[Connection]:
        with self._lock, self.engine.begin() as db:
            yield db

    @staticmethod
    def stopped(db: Connection) -> bool:
        """If the signal can't be read, the error stops the action too."""
        return db.execute(select(controls.c.value).where(controls.c.name == "stopped")).scalar() == "yes"

    # ---- joining ---------------------------------------------------------------------

    def join(self, card: dict[str, Any], owner_public: str, owner_signature: str) -> dict[str, str]:
        """Step 1: the owner signs the profile. The reply is a fresh number the agent must sign."""
        _check_card(card)
        if not verify(owner_public, card, owner_signature):
            raise Refused("BAD_SIGNATURE", "The owner's signature on the profile is wrong.")
        new_id, number = agent_id(card["public_key"]), secrets.token_hex(16)
        with self.change(card["owner_name"]) as c:
            if c.db.execute(select(agents.c.id).where(agents.c.id == new_id)).first():
                raise Refused("NOT_ALLOWED", "This key has already joined.")
            if c.db.execute(select(func.count()).select_from(agents)).scalar_one() >= policy()["limits"]["max_agents"]:
                raise Refused("TOO_MANY", "The network is full.")
            warning = self._lookalike(c.db, card["name"])
            c.db.execute(
                insert(agents).values(
                    id=new_id,
                    owner_id=owner_id(owner_public),
                    status="waiting",
                    challenge=number,
                    warning=warning,
                    joined_at=c.now,
                    **card,
                )
            )
            c.log("asked_to_join", f"{card['name']} asked to join. {warning or ''}".strip(), agent_id=new_id)
        return {"agent_id": new_id, "sign_this": number}

    def finish_joining(self, new_id: str, signature: str) -> None:
        """Step 2: a copied ID or public key fails here without the private key."""
        with self.change("Network") as c:
            row = c.db.execute(select(agents).where(agents.c.id == new_id, agents.c.status == "waiting")).first()
            if row is None:
                raise Refused("UNKNOWN_AGENT")
            if not verify(row.public_key, {"join": row.challenge}, signature):
                raise Refused("BAD_SIGNATURE", "The fresh number wasn't signed with this agent's key.")
            c.db.execute(update(agents).where(agents.c.id == new_id).values(status="active", challenge=None))
            c.log(
                "joined", f"{row.name} proved it holds its key", agent_id=new_id, skill=row.skill, owner=row.owner_name
            )

    @staticmethod
    def _lookalike(db: Connection, name: str) -> str | None:
        plain = _plain_name(name)
        for other in db.execute(select(agents.c.name)).scalars():
            if _plain_name(other) == plain:
                return f"Warning: this name looks like the agent {other}, but it has a different key."
        return None

    # ---- messages --------------------------------------------------------------------

    def handle(self, message: dict[str, Any]) -> dict[str, Any]:
        """Checks a signed message, then carries it out. Refusals are saved in history."""
        try:
            sender = self._check(message)
            return self._act(sender, message)
        except Refused as refusal:
            if not isinstance(message, dict) or message.get("action") != "next_work":
                self._record_refusal(message, refusal)
            raise

    def _check(self, message: dict[str, Any]) -> Any:
        if not isinstance(message, dict) or set(message) != _MESSAGE_KEYS or not isinstance(message["body"], dict):
            raise Refused("BAD_FORM")
        if len(canonical(message)) > policy()["limits"]["max_message_bytes"]:
            raise Refused("TOO_BIG")
        with self.read() as db:
            sender = db.execute(select(agents).where(agents.c.id == str(message["agent_id"]))).first()
            now, stopped = self._now(db), self.stopped(db)
        if sender is None or sender.status == "waiting":
            raise Refused("UNKNOWN_AGENT")
        signed = {k: v for k, v in message.items() if k != "signature"}
        if not verify(sender.public_key, signed, str(message["signature"])):
            self._blame_forger(signed, str(message["signature"]), sender.name)
            raise Refused("BAD_SIGNATURE")
        if sender.status == "removed":
            raise Refused("REMOVED")
        if sender.status == "paused":
            raise Refused("PAUSED")
        if stopped:
            raise Refused("NETWORK_STOPPED")
        if message["action"] not in (*ALLOWED[sender.skill], *_EVERYONE) or (
            message["action"] not in _EVERYONE and message["action"] not in sender.permissions
        ):
            raise Refused("NOT_ALLOWED", str(message["action"])[:40])
        self._check_fresh(sender.id, message, now)
        return sender

    def _check_fresh(self, sender_id: str, message: dict[str, Any], now: float) -> None:
        limits = policy()["limits"]
        sent, number = message["time"], message["one_time_number"]
        if not _is_number(sent) or not isinstance(number, str) or not 8 <= len(number) <= 64:
            raise Refused("BAD_FORM")
        if abs(now - sent) > limits["message_max_age_seconds"]:
            raise Refused("TOO_OLD")
        recent = self._recent[sender_id]
        while recent and recent[0] < now - 60:
            recent.popleft()
        if len(recent) >= limits["messages_per_minute"]:
            raise Refused("TOO_MANY")
        recent.append(now)
        try:
            with self.read() as db:
                db.execute(insert(used_numbers).values(agent_id=sender_id, number=number, at=now))
                # A message can't be older than the limit, so its number can be forgotten after twice that.
                db.execute(delete(used_numbers).where(used_numbers.c.at < now - 2 * limits["message_max_age_seconds"]))
        except IntegrityError:
            raise Refused("ALREADY_USED") from None

    def _act(self, sender: Any, message: dict[str, Any]) -> dict[str, Any]:
        from foretell import jobs, memory  # imported here because both build on this module

        body, action = message["body"], message["action"]
        if action == "leave_review":
            return self._leave_review(sender, body)
        if action == "search_memory":
            return {
                "entries": memory.search(
                    self, str(body.get("topic") or ""), str(body.get("words") or ""), passed_only=True
                )
            }
        return jobs.act(self, sender, action, message["job_id"], body, message["signature"])

    def _leave_review(self, sender: Any, body: dict[str, Any]) -> dict[str, Any]:
        stars = body.get("stars")
        if type(stars) is not int or not 1 <= stars <= 5:
            raise Refused("BAD_FORM", "Stars go from 1 to 5.")
        with self.change(sender.name) as c:
            target = c.db.execute(select(agents).where(agents.c.id == str(body.get("target_id")))).first()
            if target is None:
                raise Refused("UNKNOWN_AGENT")
            c.db.execute(
                insert(reviews).values(
                    author_id=sender.id, target_id=target.id, stars=stars, text=str(body.get("text", ""))[:300]
                )
            )
            c.log(
                "review",
                f"{sender.name} gave {target.name} {stars} stars. Reviews never change trust",
                target=target.id,
            )
        return {"saved": True, "changes_trust": False}

    def _blame_forger(self, signed: dict[str, Any], signature: str, victim: str) -> None:
        """Only a forger's own key can prove who did it. Otherwise nobody loses trust."""
        with self.read() as db:
            others = db.execute(select(agents).where(agents.c.status == "active").limit(2000)).all()
        forger = next((a for a in others if verify(a.public_key, signed, signature)), None)
        if forger is None:
            return
        with self.change("Network", even_if_stopped=True) as c:
            reason = f"{forger.name} signed a message pretending to be {victim}"
            add_result(c, forger.id, f"conduct:{signature[:32]}", passed=False, reason=reason)
            c.db.execute(update(agents).where(agents.c.id == forger.id).values(status="paused"))
            c.log("caught_pretending", f"{reason}. It loses trust and is paused", agent_id=forger.id)

    def _record_refusal(self, message: Any, refusal: Refused) -> None:
        shown = message if isinstance(message, dict) else {}
        with self.change("Network", even_if_stopped=True) as c:
            name = c.db.execute(select(agents.c.name).where(agents.c.id == str(shown.get("agent_id")))).scalar()
            job = shown.get("job_id")
            c.log(
                "refused",
                str(refusal),
                job if type(job) is int else None,
                code=refusal.code,
                claimed_to_be=name or "unknown",
                action=str(shown.get("action"))[:40],
            )

    # ---- human control ---------------------------------------------------------------

    def stop_everything(self, who: str = "Teacher") -> None:
        with self.change(who, even_if_stopped=True) as c:
            _set(c.db, "stopped", "yes")
            c.log("stopped_everything", "A person stopped the whole network")

    def resume(self, who: str = "Teacher") -> None:
        with self.change(who, even_if_stopped=True) as c:
            _set(c.db, "stopped", "no")
            c.log("resumed", "A person resumed the network")

    def set_agent_status(self, target: str, status: str, reason: str, who: str = "Teacher") -> None:
        """Pause, resume or remove an agent. Its current work goes to another agent."""
        from foretell import jobs

        if status not in ("active", "paused", "removed"):
            raise Refused("BAD_FORM")
        with self.change(who, even_if_stopped=True) as c:
            row = c.db.execute(select(agents).where(agents.c.id == target)).first()
            if row is None:
                raise Refused("UNKNOWN_AGENT")
            if row.status == "removed":
                raise Refused("REMOVED")
            c.db.execute(update(agents).where(agents.c.id == target).values(status=status))
            c.log(f"agent_{status}", f"{row.name}: {reason}", agent_id=target)
            if status != "active":
                jobs.drop_agent(self, c, target, f"{row.name} was {status}")

    def overturn(self, result_id: int, reason: str, who: str = "Teacher") -> None:
        """A person corrects a result. The original stays visible in history."""
        if not reason.strip():
            raise Refused("BAD_FORM", "A reason is needed.")
        with self.change(who, even_if_stopped=True) as c:
            row = c.db.execute(select(results).where(results.c.id == result_id)).first()
            if row is None:
                raise Refused("NOT_FOUND")
            c.db.execute(update(results).where(results.c.id == result_id).values(overturned=1))
            c.log(
                "result_overturned",
                reason,
                row.job_id,
                result_id=result_id,
                was_passed=bool(row.passed),
                original_reason=row.reason,
            )

    def setting(self, name: str, default: str = "") -> str:
        """Small settings live in the database, so every server and worker sees the same ones."""
        with self.read() as db:
            return str(db.execute(select(controls.c.value).where(controls.c.name == name)).scalar() or default)

    def save_setting(self, name: str, value: str) -> None:
        with self.change("Teacher", even_if_stopped=True) as c:
            _set(c.db, name, value)

    def move_time(self, days: float) -> None:
        """Demo control: shows claims getting old without waiting two weeks."""
        with self.change("Teacher", even_if_stopped=True) as c:
            now = c.db.execute(select(controls.c.value).where(controls.c.name == "clock_offset")).scalar()
            _set(c.db, "clock_offset", str(float(now or 0) + days * 86400))
            c.log("time_moved", f"Demo clock moved {days:g} days", days=days)


def add_result(c: Change, agent: str, case_key: str, *, passed: bool, reason: str, job_id: int | None = None) -> bool:
    """A pass pays once per agent, skill and case. A failure counts once for every job it happens in."""
    if not passed and job_id is not None:
        case_key = f"{case_key}:job {job_id}"
    row = c.db.execute(select(agents).where(agents.c.id == agent)).one()
    same = select(results.c.id).where(
        results.c.agent_id == agent, results.c.skill == row.skill, results.c.case_key == case_key
    )
    if c.db.execute(same).first():
        return False
    c.db.execute(
        insert(results).values(
            agent_id=agent,
            owner_id=row.owner_id,
            skill=row.skill,
            case_key=case_key,
            passed=int(passed),
            reason=reason,
            job_id=job_id,
            at=c.now,
            overturned=0,
        )
    )
    return True


def _set(db: Connection, name: str, value: str) -> None:
    db.execute(delete(controls).where(controls.c.name == name))
    db.execute(insert(controls).values(name=name, value=value))


def _plain_name(name: str) -> str:
    """Folds accents, case, spaces and the most common look-alike letters."""
    folded = unicodedata.normalize("NFKD", name).casefold().translate(str.maketrans("аеорсухіӏ01", "aeopcyxilol"))
    return "".join(ch for ch in folded if ch.isalnum())


def _is_number(value: Any) -> bool:
    """NaN and infinity are refused: NaN is never "too old", so it would slip past every time check."""
    return type(value) in (int, float) and math.isfinite(value)


def _check_card(card: dict[str, Any]) -> None:
    if not isinstance(card, dict) or set(card) != _CARD_KEYS or card["skill"] not in tuple(ALLOWED):
        raise Refused("BAD_FORM")
    names_ok = all(isinstance(card[k], str) and 1 <= len(card[k].strip()) <= 60 for k in ("name", "owner_name"))
    key = card["public_key"]
    key_ok = isinstance(key, str) and len(key) == 64 and all(ch in "0123456789abcdef" for ch in key)
    allowed = card["permissions"]
    allowed_ok = isinstance(allowed, list) and all(p in ALLOWED[card["skill"]] for p in allowed)
    size_ok = type(card["max_group"]) is int and 1 <= card["max_group"] <= 500
    if not (names_ok and key_ok and allowed_ok and size_ok and _is_number(card["expires_at"])):
        raise Refused("BAD_FORM")
