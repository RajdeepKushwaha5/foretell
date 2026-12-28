"""Loads the policy numbers and the topic map, and checks both at startup."""

from __future__ import annotations

import hashlib
import json
import tomllib
from dataclasses import dataclass
from functools import lru_cache
from importlib.resources import files
from typing import Any


@dataclass(frozen=True)
class Topic:
    id: str
    name: str
    needs: tuple[str, ...]


def _read(name: str) -> str:
    return files("foretell").joinpath("data", name).read_text(encoding="utf-8")


@lru_cache(maxsize=1)
def policy() -> dict[str, dict[str, Any]]:
    return tomllib.loads(_read("policy.toml"))


@lru_cache(maxsize=1)
def policy_hash() -> str:
    """Saved with every job, so an old result can be explained after a settings change."""
    return hashlib.sha256(json.dumps(policy(), sort_keys=True).encode()).hexdigest()


def check_topics(raw: list[dict[str, Any]]) -> dict[str, Topic]:
    """Reject unknown links and loops. A topic can never depend on itself."""
    topics = {t["id"]: Topic(t["id"], t["name"], tuple(t["needs"])) for t in raw}
    if len(topics) != len(raw):
        raise ValueError("Two topics share an ID")
    for topic in topics.values():
        for need in topic.needs:
            if need not in topics:
                raise ValueError(f"{topic.id} needs unknown topic {need}")
    ordered: set[str] = set()
    while len(ordered) < len(topics):
        ready = {t.id for t in topics.values() if t.id not in ordered and set(t.needs) <= ordered}
        if not ready:
            raise ValueError("The topic map contains a loop")
        ordered |= ready
    return topics


@lru_cache(maxsize=1)
def topics() -> dict[str, Topic]:
    return check_topics(json.loads(_read("topics.json")))


@lru_cache(maxsize=64)
def unlocks(topic_id: str) -> frozenset[str]:
    """Every topic that depends on this one, directly or through others."""
    direct = {t.id for t in topics().values() if topic_id in t.needs}
    return frozenset(direct.union(*(unlocks(t) for t in direct))) if direct else frozenset()
