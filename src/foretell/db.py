"""Tables. The same code runs on SQLite and PostgreSQL.

Tables with school data carry a school_id, so schools can later move to separate databases.
"""

from __future__ import annotations

from sqlalchemy import (
    JSON,
    Column,
    Engine,
    Float,
    Index,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    UniqueConstraint,
    create_engine,
    event,
)
from sqlalchemy.pool import StaticPool

meta = MetaData()

agents = Table(
    "agents",
    meta,
    Column("id", String(32), primary_key=True),
    Column("name", String(60), nullable=False),
    Column("owner_id", String(32), nullable=False, index=True),
    Column("owner_name", String(60), nullable=False),
    Column("public_key", String(64), nullable=False),
    Column("skill", String(40), nullable=False, index=True),
    Column("permissions", JSON, nullable=False),
    Column("max_group", Integer, nullable=False),
    Column("status", String(20), nullable=False),  # waiting, active, paused, removed
    Column("challenge", String(64)),
    Column("warning", Text),
    Column("expires_at", Float, nullable=False),
    Column("joined_at", Float, nullable=False),
)
used_numbers = Table(
    "used_numbers",
    meta,
    Column("agent_id", String(32), primary_key=True),
    Column("number", String(64), primary_key=True),
    Column("at", Float, nullable=False),
)
jobs = Table(
    "jobs",
    meta,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("school_id", String(40), nullable=False),
    Column("class_ref", String(20), nullable=False),
    Column("topic", String(40), nullable=False),
    Column("kind", String(12), nullable=False),  # real, practice or trial
    Column("state", String(24), nullable=False, index=True),
    Column("round", Integer, nullable=False),
    Column("students", JSON, nullable=False),
    Column("secret_hash", String(64), nullable=False),
    Column("students_hash", String(64), nullable=False),
    Column("claims_hash", String(64)),
    Column("challenge_hash", String(64)),
    Column("finder_id", String(32)),
    Column("challenger_id", String(32)),
    Column("coach_id", String(32)),
    Column("excluded", JSON, nullable=False),
    Column("replacements", Integer, nullable=False),
    Column("note", Text),
    Column("policy_hash", String(64), nullable=False),
    Column("opened_at", Float, nullable=False),
    Column("step_since", Float, nullable=False),
    Index("jobs_by_school", "school_id", "state"),
)
entries = Table(
    "memory_entries",
    meta,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("school_id", String(40), nullable=False),
    Column("job_id", Integer, nullable=False, index=True),
    Column("kind", String(12), nullable=False),  # claim, lesson, plan
    Column("status", String(12), nullable=False),
    Column("topic", String(40), nullable=False),
    Column("body", JSON, nullable=False),
    Column("author_id", String(32), nullable=False),
    Column("signature", String(128)),
    Column("made_at", Float, nullable=False),
    Column("tested_at", Float),
    Index("entries_by_topic", "school_id", "topic", "status"),
)
sources = Table(
    "memory_sources",
    meta,
    Column("entry_id", Integer, primary_key=True),
    Column("source", String(40), primary_key=True, index=True),  # ans_S01_00 or entry_12
)
challenges = Table(
    "challenges",
    meta,
    Column("claim_id", Integer, primary_key=True),
    Column("job_id", Integer, nullable=False, index=True),
    Column("agent_id", String(32), nullable=False),
    Column("rival", String(40)),
    Column("reason", Text, nullable=False),
    Column("questions", JSON, nullable=False),
    Column("ok", Integer, nullable=False),
    Column("check_note", Text, nullable=False),
    Column("made_with", String(60), nullable=False),
)
tests = Table(
    "tests",
    meta,
    Column("claim_id", Integer, primary_key=True),
    Column("round", Integer, primary_key=True),
    Column("number", Integer, primary_key=True),
    Column("job_id", Integer, nullable=False, index=True),
    Column("student", String(12), nullable=False),
    Column("question", JSON, nullable=False),
    Column("shows_mistake", Integer, nullable=False),
    Column("answer_text", String(40)),  # empty until the reveal
    Column("answer_key", String(40)),
)
predictions = Table(
    "predictions",
    meta,
    Column("claim_id", Integer, primary_key=True),
    Column("round", Integer, primary_key=True),
    Column("number", Integer, primary_key=True),
    Column("agent_id", String(32), primary_key=True),
    Column("job_id", Integer, nullable=False, index=True),
    Column("answer_text", String(40), nullable=False),
    Column("answer_key", String(40), nullable=False),
)
results = Table(
    "results",
    meta,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("agent_id", String(32), nullable=False, index=True),
    Column("owner_id", String(32), nullable=False, index=True),
    Column("skill", String(40), nullable=False),
    Column("case_key", String(80), nullable=False),
    Column("passed", Integer, nullable=False),
    Column("reason", Text, nullable=False),
    Column("job_id", Integer),
    Column("overturned", Integer, nullable=False, default=0),
    Column("at", Float, nullable=False),
    UniqueConstraint("agent_id", "skill", "case_key", name="one_result_per_case"),
)
reviews = Table(
    "reviews",
    meta,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("author_id", String(32), nullable=False),
    Column("target_id", String(32), nullable=False, index=True),
    Column("stars", Integer, nullable=False),
    Column("text", Text, nullable=False),
)
history = Table(
    "history",
    meta,
    Column("number", Integer, primary_key=True, autoincrement=False),
    Column("school_id", String(40), nullable=False),
    Column("at", Float, nullable=False),
    Column("actor", String(60), nullable=False),
    Column("action", String(40), nullable=False),
    Column("job_id", Integer, index=True),
    Column("reason", Text, nullable=False),
    Column("body", JSON, nullable=False),
    Column("previous", String(64), nullable=False),
    Column("hash", String(64), nullable=False),
)
controls = Table(
    "controls",
    meta,
    Column("name", String(20), primary_key=True),
    Column("value", String(200), nullable=False),
)


def connect(url: str = "sqlite://") -> Engine:
    if not url.startswith("sqlite"):
        engine = create_engine(url, pool_pre_ping=True)
        meta.create_all(engine)
        return engine
    in_memory = url in ("sqlite://", "sqlite:///:memory:")
    engine = create_engine(
        url,
        connect_args={"check_same_thread": False, "timeout": 15},
        **({"poolclass": StaticPool} if in_memory else {}),
    )

    @event.listens_for(engine, "connect")
    def _setup(raw, _record):  # type: ignore[no-untyped-def]
        raw.isolation_level = None  # we send BEGIN ourselves, so a write lock is taken up front
        if not in_memory:
            raw.execute("PRAGMA journal_mode=WAL")

    @event.listens_for(engine, "begin")
    def _begin(connection):  # type: ignore[no-untyped-def]
        connection.exec_driver_sql("BEGIN IMMEDIATE")

    meta.create_all(engine)
    return engine
