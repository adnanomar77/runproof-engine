"""Verification of RunProof proof documents.

Verification is intentionally self-contained: given a proof document, the
artifact directory it belongs to, and a public key, the verifier recomputes
everything from scratch. It does not trust any precomputed digest stored in
the proof and it does not require the RunProof engine to be installed.
"""

from __future__ import annotations

import base64
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import load_pem_public_key

from . import canonical
from .signing import PROOF_FILENAME


@dataclass
class VerificationReport:
    """Result of verifying a proof document."""

    ok: bool
    signature_ok: bool
    chain_ok: bool
    manifest_ok: bool
    errors: list[str] = field(default_factory=list)
    checked_files: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "signature_ok": self.signature_ok,
            "chain_ok": self.chain_ok,
            "manifest_ok": self.manifest_ok,
            "checked_files": self.checked_files,
            "errors": list(self.errors),
        }


def _load_public_key(public_key_pem: str) -> Ed25519PublicKey:
    key = load_pem_public_key(public_key_pem.encode("ascii"))
    if not isinstance(key, Ed25519PublicKey):
        raise TypeError("public key is not Ed25519")
    return key


def verify_signature(document: dict[str, Any]) -> tuple[bool, list[str]]:
    """Verify the Ed25519 signature over the proof payload."""
    errors: list[str] = []
    signature_b64 = document.get("signature")
    public_key_pem = document.get("public_key")
    if not isinstance(signature_b64, str) or not signature_b64:
        return False, ["missing signature"]
    if not isinstance(public_key_pem, str) or not public_key_pem:
        return False, ["missing public_key"]

    payload = {k: v for k, v in document.items() if k != "signature"}
    payload_bytes = canonical.dumps_bytes(payload)
    try:
        public_key = _load_public_key(public_key_pem)
        public_key.verify(base64.b64decode(signature_b64), payload_bytes)
    except InvalidSignature:
        errors.append("signature does not match payload")
        return False, errors
    except (ValueError, TypeError) as error:
        errors.append(f"invalid signature material: {error}")
        return False, errors
    return True, errors


def verify_chain(document: dict[str, Any], artifact_dir: Path) -> tuple[bool, list[str], int]:
    """Recompute the hash chain from disk and compare it to the document."""
    errors: list[str] = []
    chain = document.get("chain")
    if not isinstance(chain, list) or not chain:
        return False, ["missing chain"], 0

    prev_digest = "0" * 64
    checked = 0
    for expected_index, entry in enumerate(chain):
        if not isinstance(entry, dict):
            errors.append(f"chain entry {expected_index} is not an object")
            break
        path_name = entry.get("path")
        expected_digest = entry.get("digest")
        expected_prev = entry.get("prev_digest")
        expected_file_sha = entry.get("file_sha256")
        if not all(isinstance(x, str) for x in (path_name, expected_digest, expected_prev, expected_file_sha)):
            errors.append(f"chain entry {expected_index} has invalid fields")
            break
        if expected_prev != prev_digest:
            errors.append(
                f"chain entry {expected_index} prev_digest mismatch: "
                f"expected {prev_digest}, found {expected_prev}"
            )
        target = artifact_dir / str(path_name)
        if not target.exists():
            errors.append(f"file missing: {path_name}")
            break
        actual_file_sha = canonical.sha256_hex(target.read_bytes())
        if actual_file_sha != expected_file_sha:
            errors.append(f"file hash mismatch: {path_name}")
        recomputed_digest = canonical.digest(
            {
                "prev": expected_prev,
                "path": path_name,
                "file_sha256": actual_file_sha,
            }
        )
        if recomputed_digest != expected_digest:
            errors.append(f"chain digest mismatch at entry {expected_index}")
        prev_digest = str(expected_digest)
        checked += 1

    chain_root = document.get("chain_root")
    if isinstance(chain_root, str) and chain_root != prev_digest:
        errors.append("chain_root does not match final chain digest")

    # Every file present in the artifact must be covered by the chain, except
    # the proof document itself. Otherwise an attacker could add new files
    # (for example under inputs/) without invalidating the chain.
    covered = {str(entry.get("path")) for entry in chain if isinstance(entry, dict)}
    try:
        for path in artifact_dir.rglob("*"):
            if not path.is_file():
                continue
            relative = path.relative_to(artifact_dir).as_posix()
            if relative in {PROOF_FILENAME, "evidence_score.json"}:
                continue
            if relative not in covered:
                errors.append(f"file not covered by chain: {relative}")
    except OSError:
        pass

    return (len(errors) == 0), errors, checked


def verify_manifest(document: dict[str, Any], artifact_dir: Path) -> tuple[bool, list[str]]:
    """Verify that manifest.json still matches the signed digest."""
    errors: list[str] = []
    expected = document.get("manifest_sha256")
    if not isinstance(expected, str):
        return False, ["missing manifest_sha256"]
    manifest_path = artifact_dir / "manifest.json"
    if not manifest_path.exists():
        return False, ["manifest.json missing from artifact"]
    actual = canonical.sha256_hex(manifest_path.read_bytes())
    if actual != expected:
        errors.append("manifest.json changed since proof was created")
    return (len(errors) == 0), errors


def verify_artifact(
    artifact_dir: Path,
    *,
    public_key_pem: str | None = None,
    require_trusted_key: bool = True,
    revoked_key_ids: set[str] | None = None,
) -> VerificationReport:
    """Verify an artifact's proof.json from scratch.

    By default a trusted public key MUST be supplied. Without it, the proof
    embedded key can be forged by anyone who re-signs the manifest, so the
    result would only establish internal consistency, not authenticity. Pass
    ``require_trusted_key=False`` to explicitly opt into that weaker check.
    """
    if require_trusted_key and not public_key_pem:
        return VerificationReport(
            ok=False,
            signature_ok=False,
            chain_ok=False,
            manifest_ok=False,
            errors=["no trusted public key supplied; pass public_key_pem or set require_trusted_key=False"],
        )
    proof_path = artifact_dir / PROOF_FILENAME
    if not proof_path.exists():
        return VerificationReport(
            ok=False,
            signature_ok=False,
            chain_ok=False,
            manifest_ok=False,
            errors=[f"proof.json not found in {artifact_dir}"],
        )
    try:
        document = json.loads(proof_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        return VerificationReport(
            ok=False,
            signature_ok=False,
            chain_ok=False,
            manifest_ok=False,
            errors=[f"cannot parse proof.json: {error}"],
        )

    if revoked_key_ids:
        doc_key_id = str(document.get("key_id", ""))
        if doc_key_id and doc_key_id in revoked_key_ids:
            return VerificationReport(
                ok=False,
                signature_ok=False,
                chain_ok=False,
                manifest_ok=False,
                errors=[f"key {doc_key_id} is revoked"],
            )

    signature_ok, sig_errors = verify_signature(document)
    chain_ok, chain_errors, checked = verify_chain(document, artifact_dir)
    manifest_ok, manifest_errors = verify_manifest(document, artifact_dir)

    if public_key_pem:
        embedded = str(document.get("public_key", "")).strip()
        expected = public_key_pem.strip()
        if embedded != expected:
            sig_errors = list(sig_errors) + ["proof was signed with a different key"]
            signature_ok = False

    all_errors = list(sig_errors) + list(chain_errors) + list(manifest_errors)
    ok = signature_ok and chain_ok and manifest_ok and not sig_errors
    return VerificationReport(
        ok=ok,
        signature_ok=signature_ok,
        chain_ok=chain_ok,
        manifest_ok=manifest_ok,
        errors=all_errors,
        checked_files=checked,
    )


def verify_proof_file(proof_path: Path, artifact_dir: Path) -> VerificationReport:
    """Verify a standalone proof.json against an artifact directory."""
    if not proof_path.exists():
        return VerificationReport(
            ok=False, signature_ok=False, chain_ok=False, manifest_ok=False,
            errors=[f"proof file not found: {proof_path}"],
        )
    try:
        document = json.loads(proof_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        return VerificationReport(
            ok=False, signature_ok=False, chain_ok=False, manifest_ok=False,
            errors=[f"cannot parse proof file: {error}"],
        )
    signature_ok, sig_errors = verify_signature(document)
    chain_ok, chain_errors, checked = verify_chain(document, artifact_dir)
    manifest_ok, manifest_errors = verify_manifest(document, artifact_dir)
    all_errors = list(sig_errors) + list(chain_errors) + list(manifest_errors)
    return VerificationReport(
        ok=signature_ok and chain_ok and manifest_ok,
        signature_ok=signature_ok,
        chain_ok=chain_ok,
        manifest_ok=manifest_ok,
        errors=all_errors,
        checked_files=checked,
    )
