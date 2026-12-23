#!/usr/bin/env python3
"""Standalone verifier for RunProof proof.json files.

This script deliberately does NOT import from runproof_engine. It duplicates
the minimal canonical-JSON and hashing logic inline so that a third party can
verify a proof without trusting the code that produced it.

Dependencies: Python 3.10+ and the `cryptography` package.

Usage:
    python standalone_verify.py <artifact_dir>
    python standalone_verify.py <artifact_dir> --proof <proof.json>
    python standalone_verify.py <artifact_dir> --json
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import load_pem_public_key


def canonical_dumps(value) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def verify_signature(document: dict) -> tuple[bool, list[str]]:
    errors: list[str] = []
    signature_b64 = document.get("signature")
    public_key_pem = document.get("public_key")
    if not isinstance(signature_b64, str) or not signature_b64:
        return False, ["missing signature"]
    if not isinstance(public_key_pem, str) or not public_key_pem:
        return False, ["missing public_key"]
    payload = {k: v for k, v in document.items() if k != "signature"}
    payload_bytes = canonical_dumps(payload).encode("utf-8")
    try:
        key = load_pem_public_key(public_key_pem.encode("ascii"))
        if not isinstance(key, Ed25519PublicKey):
            return False, ["public key is not Ed25519"]
        key.verify(base64.b64decode(signature_b64), payload_bytes)
    except InvalidSignature:
        return False, ["signature does not match payload"]
    except (ValueError, TypeError) as error:
        return False, [f"invalid signature material: {error}"]
    return True, errors


def verify_chain(document: dict, artifact_dir: Path) -> tuple[bool, list[str], int]:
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
            errors.append(f"chain entry {expected_index} prev_digest mismatch")
        target = artifact_dir / str(path_name)
        if not target.exists():
            errors.append(f"file missing: {path_name}")
            break
        actual_file_sha = sha256_hex(target.read_bytes())
        if actual_file_sha != expected_file_sha:
            errors.append(f"file hash mismatch: {path_name}")
        recomputed_digest = sha256_hex(
            canonical_dumps(
                {
                    "prev": expected_prev,
                    "path": path_name,
                    "file_sha256": actual_file_sha,
                }
            ).encode("utf-8")
        )
        if recomputed_digest != expected_digest:
            errors.append(f"chain digest mismatch at entry {expected_index}")
        prev_digest = str(expected_digest)
        checked += 1
    chain_root = document.get("chain_root")
    if isinstance(chain_root, str) and chain_root != prev_digest:
        errors.append("chain_root does not match final chain digest")

    # Every file in the artifact must be covered by the chain, except the
    # proof document itself (which cannot sign itself).
    covered = {str(entry.get("path")) for entry in chain if isinstance(entry, dict)}
    try:
        for path in artifact_dir.rglob("*"):
            if not path.is_file():
                continue
            relative = path.relative_to(artifact_dir).as_posix()
            if relative in {"proof.json", "evidence_score.json"}:
                continue
            if relative not in covered:
                errors.append(f"file not covered by chain: {relative}")
    except OSError:
        pass

    return (len(errors) == 0), errors, checked


def verify_manifest(document: dict, artifact_dir: Path) -> tuple[bool, list[str]]:
    expected = document.get("manifest_sha256")
    if not isinstance(expected, str):
        return False, ["missing manifest_sha256"]
    manifest_path = artifact_dir / "manifest.json"
    if not manifest_path.exists():
        return False, ["manifest.json missing from artifact"]
    if sha256_hex(manifest_path.read_bytes()) != expected:
        return False, ["manifest.json changed since proof was created"]
    return True, []


def verify(artifact_dir: Path, proof_path: Path | None = None, public_key_pem: str | None = None) -> dict:
    if not public_key_pem:
        return {
            "ok": False,
            "errors": ["no trusted public key supplied; pass --public-key <file.pem>"],
            "checked_files": 0,
        }
    proof_file = proof_path or (artifact_dir / "proof.json")
    if not proof_file.exists():
        return {"ok": False, "errors": [f"proof file not found: {proof_file}"], "checked_files": 0}
    try:
        document = json.loads(proof_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        return {"ok": False, "errors": [f"cannot parse proof: {error}"], "checked_files": 0}

    embedded = str(document.get("public_key", "")).strip()
    if embedded != public_key_pem.strip():
        return {
            "ok": False,
            "signature_ok": False,
            "chain_ok": False,
            "manifest_ok": False,
            "errors": ["proof was signed with a different key than the trusted one"],
            "checked_files": 0,
        }
    signature_ok, sig_errors = verify_signature(document)
    chain_ok, chain_errors, checked = verify_chain(document, artifact_dir)
    manifest_ok, manifest_errors = verify_manifest(document, artifact_dir)
    errors = sig_errors + chain_errors + manifest_errors
    return {
        "ok": signature_ok and chain_ok and manifest_ok,
        "signature_ok": signature_ok,
        "chain_ok": chain_ok,
        "manifest_ok": manifest_ok,
        "checked_files": checked,
        "errors": errors,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Standalone RunProof proof verifier")
    parser.add_argument("artifact_dir", type=Path)
    parser.add_argument("--proof", type=Path, default=None)
    parser.add_argument("--public-key", type=Path, required=True, help="trusted Ed25519 public key PEM")
    parser.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args(argv)

    report = verify(
        args.artifact_dir.expanduser().resolve(),
        args.proof,
        args.public_key.read_text(encoding="utf-8"),
    )
    if args.as_json:
        print(json.dumps(report, indent=2))
    else:
        print(f"ok: {report['ok']}")
        for key in ("signature_ok", "chain_ok", "manifest_ok"):
            if key in report:
                print(f"{key}: {report[key]}")
        print(f"checked_files: {report.get('checked_files', 0)}")
        for err in report.get("errors", []):
            print(f"error: {err}")
    return 0 if report["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
