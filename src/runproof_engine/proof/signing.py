"""Signing and hash-chain construction for RunProof artifacts.

Two independent guarantees are produced:

1. **Hash chain** — an ordered list of entries, each covering the previous
   entry's digest plus the digest of one artifact file. Reordering, deleting,
   or editing any covered file invalidates the chain from that point on.

2. **Signature** — an Ed25519 signature over the canonical form of the proof
   document (chain root + manifest digest + metadata). Anyone holding the
   public key can verify it without running RunProof.
"""

from __future__ import annotations

import base64
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import canonical
from .keys import KeyPair, ProofKeyError

PROOF_FILENAME = "proof.json"
PROOF_SCHEMA_VERSION = "1"

# Files hashed first (in this exact order) so critical metadata is always at
# the head of the chain. Every remaining file in the artifact is appended in
# sorted path order afterwards.
_CHAIN_FILE_ORDER = (
    "manifest.json",
    "provenance.json",
    "integrity.json",
)

# Files that must never be part of the chain: the proof signs the chain, so it
# cannot contain itself.
_CHAIN_EXCLUDED = {"proof.json", "evidence_score.json"}


@dataclass
class ChainEntry:
    """One link in the hash chain."""

    index: int
    path: str
    file_sha256: str
    prev_digest: str
    digest: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "path": self.path,
            "file_sha256": self.file_sha256,
            "prev_digest": self.prev_digest,
            "digest": self.digest,
        }


@dataclass
class ProofDocument:
    """The signed proof document written to ``proof.json``."""

    schema_version: str
    algorithm: str
    created_at: str
    manifest_sha256: str
    chain_root: str
    chain: list[ChainEntry] = field(default_factory=list)
    public_key: str = ""
    key_id: str = ""
    signature: str = ""

    def signing_payload(self) -> dict[str, Any]:
        """Return the canonical structure that is signed."""
        return {
            "schema_version": self.schema_version,
            "algorithm": self.algorithm,
            "created_at": self.created_at,
            "manifest_sha256": self.manifest_sha256,
            "chain_root": self.chain_root,
            "chain": [entry.to_dict() for entry in self.chain],
            "public_key": self.public_key,
            "key_id": self.key_id,
        }

    def to_dict(self) -> dict[str, Any]:
        payload = self.signing_payload()
        payload["signature"] = self.signature
        return payload


def _digest_for_entry(prev_digest: str, path: str, file_sha256: str) -> str:
    return canonical.digest(
        {
            "prev": prev_digest,
            "path": path,
            "file_sha256": file_sha256,
        }
    )


def _all_artifact_files(artifact_dir: Path) -> list[str]:
    """Return every regular file in the artifact as POSIX-style relative paths."""
    result: list[str] = []
    for path in artifact_dir.rglob("*"):
        if not path.is_file():
            continue
        relative = path.relative_to(artifact_dir).as_posix()
        if relative in _CHAIN_EXCLUDED:
            continue
        result.append(relative)
    return sorted(result)


def build_chain(artifact_dir: Path, *, extra_files: list[str] | None = None) -> list[ChainEntry]:
    """Build the hash chain over every file in the artifact.

    The three core files always come first (so their digests are stable and
    easy to inspect), followed by any remaining file in sorted path order.
    """
    entries: list[ChainEntry] = []
    prev_digest = "0" * 64  # genesis
    seen: set[str] = set()
    file_order: list[str] = []
    for name in _CHAIN_FILE_ORDER:
        if (artifact_dir / name).exists():
            file_order.append(name)
            seen.add(name)
    if extra_files:
        for name in extra_files:
            if name not in seen:
                file_order.append(name)
                seen.add(name)
    for name in _all_artifact_files(artifact_dir):
        if name not in seen:
            file_order.append(name)
            seen.add(name)
    for index, name in enumerate(file_order):
        target = artifact_dir / name
        if not target.exists():
            continue
        file_sha256 = canonical.sha256_hex(target.read_bytes())
        digest = _digest_for_entry(prev_digest, name, file_sha256)
        entries.append(
            ChainEntry(
                index=index,
                path=name,
                file_sha256=file_sha256,
                prev_digest=prev_digest,
                digest=digest,
            )
        )
        prev_digest = digest
    return entries


def create_proof(artifact_dir: Path, key_pair: KeyPair) -> ProofDocument:
    """Create a signed proof document for an artifact directory."""
    manifest_path = artifact_dir / "manifest.json"
    if not manifest_path.exists():
        raise ProofKeyError(f"manifest.json not found in {artifact_dir}")
    manifest_sha = canonical.sha256_hex(manifest_path.read_bytes())
    chain = build_chain(artifact_dir)
    chain_root = chain[-1].digest if chain else "0" * 64
    public_pem = key_pair.public_bytes_pem().decode("ascii")
    key_id = canonical.sha256_hex(public_pem.encode("ascii"))[:16]

    document = ProofDocument(
        schema_version=PROOF_SCHEMA_VERSION,
        algorithm="ed25519",
        created_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        manifest_sha256=manifest_sha,
        chain_root=chain_root,
        chain=chain,
        public_key=public_pem,
        key_id=key_id,
    )
    payload_bytes = canonical.dumps_bytes(document.signing_payload())
    signature = key_pair.sign(payload_bytes)
    document.signature = base64.b64encode(signature).decode("ascii")
    return document


def write_proof(artifact_dir: Path, document: ProofDocument) -> Path:
    """Write ``proof.json`` into the artifact directory."""
    path = artifact_dir / PROOF_FILENAME
    path.write_text(
        json.dumps(document.to_dict(), indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return path
