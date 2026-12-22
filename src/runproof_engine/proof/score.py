"""Evidence Completeness Score for RunProof artifacts.

The score answers a narrow question: *how much evidence does this artifact
contain for someone who needs to trust or reproduce it later?* It is NOT a
probabilistic confidence in the correctness of the result, and it must never
be presented as such.

Each criterion contributes a fixed number of points. The total is bounded to
[0, 100] and is accompanied by a list of findings so users can see exactly
why they lost points and what to add.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import canonical
from .signing import PROOF_FILENAME

_SCORE_SCHEMA = "1"


@dataclass
class Finding:
    """A single scored criterion."""

    code: str
    description: str
    points: int
    max_points: int
    passed: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "description": self.description,
            "points": self.points,
            "max_points": self.max_points,
            "passed": self.passed,
        }


@dataclass
class EvidenceScore:
    """The computed score plus per-criterion findings."""

    score: int
    grade: str
    findings: list[Finding] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": _SCORE_SCHEMA,
            "score": self.score,
            "grade": self.grade,
            "findings": [f.to_dict() for f in self.findings],
        }


def _grade(score: int) -> str:
    if score >= 90:
        return "A"
    if score >= 75:
        return "B"
    if score >= 60:
        return "C"
    if score >= 40:
        return "D"
    return "F"


def _has_inputs(manifest: dict[str, Any]) -> bool:
    inputs = manifest.get("inputs") or []
    return bool(inputs) and all(
        isinstance(item, dict) and item.get("fingerprint") for item in inputs
    )


def _has_outputs(manifest: dict[str, Any]) -> bool:
    return bool(manifest.get("outputs"))


def _has_environment(artifact_dir: Path, manifest: dict[str, Any]) -> bool:
    if (artifact_dir / "environment" / "environment.lock.json").exists():
        return True
    env = manifest.get("environment")
    return bool(env)


def _has_provenance(artifact_dir: Path) -> bool:
    path = artifact_dir / "provenance.json"
    if not path.exists():
        return False
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    return isinstance(data, dict) and bool(data)


def _has_checks(manifest: dict[str, Any]) -> bool:
    return bool(manifest.get("checks"))


def _has_steps(manifest: dict[str, Any]) -> bool:
    return bool(manifest.get("steps"))


def _has_proof(artifact_dir: Path) -> bool:
    return (artifact_dir / PROOF_FILENAME).exists()


def _has_trace(manifest: dict[str, Any]) -> bool:
    tracing = manifest.get("tracing") or {}
    return bool(tracing.get("trace_id")) or int(tracing.get("span_count", 0) or 0) > 0


def compute_score(
    artifact_dir: Path,
    *,
    public_key_pem: str | None = None,
) -> EvidenceScore:
    """Compute an Evidence Completeness Score for an artifact directory.

    If ``public_key_pem`` is supplied, the proof is verified against that
    trusted key. Otherwise only internal consistency of the proof is checked
    and the bonus is described as untrusted.
    """
    artifact_dir = artifact_dir.expanduser().resolve()
    manifest_path = artifact_dir / "manifest.json"
    findings: list[Finding] = []

    if not manifest_path.exists():
        findings.append(Finding(
            code="manifest",
            description="manifest.json present",
            points=0,
            max_points=15,
            passed=False,
        ))
        total = 0
        return EvidenceScore(score=total, grade=_grade(total), findings=findings)

    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        manifest = {}

    criteria: list[tuple[str, str, int, bool]] = [
        ("manifest", "manifest.json present and parseable", 15, bool(manifest)),
        ("steps", "execution steps recorded", 15, _has_steps(manifest)),
        ("inputs", "all inputs carry fingerprints", 15, _has_inputs(manifest)),
        ("outputs", "outputs recorded", 10, _has_outputs(manifest)),
        ("environment", "environment lock or snapshot present", 10, _has_environment(artifact_dir, manifest)),
        ("provenance", "provenance graph present and non-empty", 10, _has_provenance(artifact_dir)),
        ("checks", "declared checks recorded", 10, _has_checks(manifest)),
        ("tracing", "distributed trace context present", 5, _has_trace(manifest)),
        ("proof", "proof.json (signed) present", 10, _has_proof(artifact_dir)),
    ]

    total = 0
    for code, description, max_points, passed in criteria:
        points = max_points if passed else 0
        total += points
        findings.append(Finding(
            code=code,
            description=description,
            points=points,
            max_points=max_points,
            passed=passed,
        ))

    # Bonus: a proof whose hash chain actually matches the artifact adds weight.
    if _has_proof(artifact_dir):
        try:
            from .verify import verify_artifact
            if public_key_pem:
                report = verify_artifact(artifact_dir, public_key_pem=public_key_pem)
                trusted = True
            else:
                report = verify_artifact(artifact_dir, require_trusted_key=False)
                trusted = False
            bonus = 5 if report.ok else 0
        except Exception:  # noqa: BLE001 - bonus must never break scoring
            bonus = 0
            trusted = bool(public_key_pem)
        if bonus:
            total += bonus
            description = (
                "signature and hash chain verify against trusted key"
                if trusted
                else "proof is internally consistent (no trusted key supplied)"
            )
            findings.append(Finding(
                code="proof_valid",
                description=description,
                points=bonus,
                max_points=5,
                passed=True,
            ))

    total = max(0, min(100, total))
    return EvidenceScore(score=total, grade=_grade(total), findings=findings)


def write_score(artifact_dir: Path, score: EvidenceScore) -> Path:
    """Persist the score as ``evidence_score.json`` inside the artifact."""
    path = artifact_dir / "evidence_score.json"
    path.write_text(
        json.dumps(score.to_dict(), indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return path


def canonical_score_bytes(score: EvidenceScore) -> bytes:
    """Return the canonical byte form of a score (used in tests)."""
    return canonical.dumps_bytes(score.to_dict())
