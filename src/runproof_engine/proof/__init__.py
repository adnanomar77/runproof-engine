"""Proof Integrity: cryptographic signatures and hash chains for RunProof artifacts."""

from __future__ import annotations

from .canonical import digest, dumps, dumps_bytes, sha256_hex
from .keys import (
    REVOKED_FILENAME,
    KeyPair,
    ProofKeyError,
    add_revoked,
    default_key_dir,
    ensure_keypair,
    generate_keypair,
    key_id_from_public_pem,
    load_keypair,
    load_public_key,
    load_revoked,
    rotate_keypair,
    save_keypair,
)
from .score import EvidenceScore, Finding, compute_score, write_score
from .signing import (
    PROOF_FILENAME,
    PROOF_SCHEMA_VERSION,
    ChainEntry,
    ProofDocument,
    build_chain,
    create_proof,
    write_proof,
)
from .verify import VerificationReport, verify_artifact, verify_proof_file

__all__ = [
    "PROOF_FILENAME",
    "PROOF_SCHEMA_VERSION",
    "REVOKED_FILENAME",
    "ChainEntry",
    "EvidenceScore",
    "Finding",
    "KeyPair",
    "ProofDocument",
    "ProofKeyError",
    "VerificationReport",
    "add_revoked",
    "build_chain",
    "compute_score",
    "create_proof",
    "default_key_dir",
    "digest",
    "dumps",
    "dumps_bytes",
    "ensure_keypair",
    "generate_keypair",
    "key_id_from_public_pem",
    "load_keypair",
    "load_public_key",
    "load_revoked",
    "rotate_keypair",
    "save_keypair",
    "sha256_hex",
    "verify_artifact",
    "verify_proof_file",
    "write_proof",
    "write_score",
]
