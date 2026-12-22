"""Sign a run artifact and verify it against a trusted public key.

Run:
    python examples/sign_and_verify.py runs/<name>/<run_id>
"""

from __future__ import annotations

import sys
from pathlib import Path

from runproof_engine.proof import (
    compute_score,
    create_proof,
    ensure_keypair,
    verify_artifact,
    write_proof,
)


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: python examples/sign_and_verify.py <artifact_dir>")
        return 2

    artifact = Path(sys.argv[1]).expanduser().resolve()
    keypair = ensure_keypair()
    document = create_proof(artifact, keypair)
    proof_path = write_proof(artifact, document)
    print(f"signed: {proof_path}")
    print(f"key_id: {document.key_id}")
    print(f"chain_root: {document.chain_root}")

    public_pem = keypair.public_bytes_pem().decode("ascii")
    report = verify_artifact(artifact, public_key_pem=public_pem)
    print(f"verify ok: {report.ok} (files checked: {report.checked_files})")
    for error in report.errors:
        print(f"  error: {error}")

    score = compute_score(artifact, public_key_pem=public_pem)
    print(f"evidence score: {score.score}/100 (grade {score.grade})")
    return 0 if report.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
