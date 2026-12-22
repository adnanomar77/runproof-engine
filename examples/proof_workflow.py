"""End-to-end Proof Integrity workflow on a fresh artifact.

Run:
    python examples/proof_workflow.py
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from runproof_engine import verified
from runproof_engine.proof import (
    compute_score,
    create_proof,
    generate_keypair,
    save_keypair,
    verify_artifact,
    write_proof,
)


def clean_rows(rows: list[dict]) -> list[dict]:
    return [row for row in rows if row["amount"] >= 0]


def total(rows: list[dict]) -> int:
    return sum(row["amount"] for row in rows)


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "runs"
        key_dir = Path(tmp) / "keys"

        with verified("sales_total", root=root) as run:
            rows = [{"amount": 10}, {"amount": 20}, {"amount": 30}]
            cleaned = run.step("clean_rows", clean_rows, rows)
            result = run.step("total", total, cleaned)
            run.assert_true(result >= 0, "total must be non-negative")
            run.output("total.json", {"total": result})

        artifact = Path(run.result.artifact_dir)
        print(f"run status: {run.result.status}")
        print(f"artifact: {artifact}")

        keypair = generate_keypair()
        save_keypair(keypair, key_dir)
        document = create_proof(artifact, keypair)
        write_proof(artifact, document)
        print(f"signed with key_id {document.key_id}")

        report = verify_artifact(
            artifact, public_key_pem=keypair.public_bytes_pem().decode("ascii")
        )
        print(f"verify ok: {report.ok} (files: {report.checked_files})")

        score = compute_score(
            artifact, public_key_pem=keypair.public_bytes_pem().decode("ascii")
        )
        print(f"evidence score: {score.score}/100 (grade {score.grade})")

        print("\nfindings:")
        for finding in score.findings:
            status = "ok" if finding.passed else "missing"
            print(f"  [{status}] {finding.code}: {finding.points}/{finding.max_points}")

        return 0 if report.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
