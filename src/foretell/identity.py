"""Keys and signatures.

An agent's ID comes from its public key. Anyone can copy an ID or a public key,
but only the holder of the private key can sign as that agent.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey


def canonical(value: Any) -> bytes:
    """One fixed way to write JSON, so both sides sign exactly the same bytes."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def digest(value: Any) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


class Key:
    def __init__(self, private: bytes | None = None) -> None:
        self._private = Ed25519PrivateKey.from_private_bytes(private) if private else Ed25519PrivateKey.generate()

    @classmethod
    def from_seed(cls, seed: str) -> Key:
        """Repeatable keys for demos and tests only."""
        return cls(hashlib.sha256(f"demo-key|{seed}".encode()).digest())

    @property
    def public(self) -> str:
        return self._private.public_key().public_bytes_raw().hex()

    @property
    def private_hex(self) -> str:
        return self._private.private_bytes_raw().hex()

    def sign(self, value: Any) -> str:
        return self._private.sign(canonical(value)).hex()


def verify(public: str, value: Any, signature: str) -> bool:
    try:
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(public)).verify(bytes.fromhex(signature), canonical(value))
    except (InvalidSignature, ValueError, TypeError):
        return False
    return True


def agent_id(public: str) -> str:
    return "ag_" + hashlib.sha256(public.encode()).hexdigest()[:16]


def owner_id(public: str) -> str:
    return "ow_" + hashlib.sha256(public.encode()).hexdigest()[:16]
