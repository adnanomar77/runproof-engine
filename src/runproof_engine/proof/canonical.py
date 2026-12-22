"""Canonical JSON serialization for deterministic fingerprinting.

The goal is a byte-for-byte stable representation of a JSON-compatible
structure: object keys are sorted, no insignificant whitespace is emitted,
and non-ASCII characters are kept as UTF-8. Numbers use Python's shortest
round-trip formatting.

This is the representation that signatures and hash chains are computed
over, so any change here changes every proof produced by the library.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

SCHEMA_VERSION = "1"


def dumps(value: Any) -> str:
    """Return a canonical JSON string for ``value``."""
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )


def dumps_bytes(value: Any) -> bytes:
    """Return canonical JSON encoded as UTF-8 bytes."""
    return dumps(value).encode("utf-8")


def sha256_hex(data: bytes) -> str:
    """Return the lowercase hexadecimal SHA-256 digest of ``data``."""
    return hashlib.sha256(data).hexdigest()


def digest(value: Any) -> str:
    """Return the SHA-256 digest of the canonical form of ``value``."""
    return sha256_hex(dumps_bytes(value))
