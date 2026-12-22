import json
from pathlib import Path

import pytest

pytest.importorskip("cryptography")

from runproof_engine.proof import (
    compute_score,
    create_proof,
    generate_keypair,
    write_proof,
    write_score,
)


def _artifact(root: Path, *, steps=None, inputs=None, outputs=None, checks=None) -> Path:
    artifact = root / "demo" / "run1"
    artifact.mkdir(parents=True)
    manifest = {
        "run": {"name": "demo", "run_id": "run1", "status": "verified"},
        "steps": steps if steps is not None else [],
        "inputs": inputs if inputs is not None else [],
        "outputs": outputs if outputs is not None else [],
        "checks": checks if checks is not None else [],
        "environment": {},
        "tracing": {"trace_id": "t1", "span_count": 1},
    }
    (artifact / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (artifact / "provenance.json").write_text("{\"nodes\": []}", encoding="utf-8")
    return artifact


def test_full_artifact_scores_high(tmp_path):
    artifact = _artifact(
        tmp_path,
        steps=[{"name": "s1"}],
        inputs=[{"fingerprint": "abc"}],
        outputs=[{"name": "out"}],
        checks=[{"name": "c1", "passed": True}],
    )
    write_proof(artifact, create_proof(artifact, generate_keypair()))
    score = compute_score(artifact)
    assert score.score >= 90
    assert score.grade == "A"


def test_minimal_artifact_scores_lower(tmp_path):
    artifact = _artifact(tmp_path)
    score = compute_score(artifact)
    assert score.score < 60
    codes = {f.code for f in score.findings if not f.passed}
    assert {"steps", "inputs", "outputs", "checks"} <= codes


def test_score_bounded_zero_to_hundred(tmp_path):
    artifact = _artifact(tmp_path)
    score = compute_score(artifact)
    assert 0 <= score.score <= 100


def test_missing_manifest_returns_zero(tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    score = compute_score(empty)
    assert score.score == 0
    assert score.grade == "F"


def test_write_score_creates_file(tmp_path):
    artifact = _artifact(tmp_path)
    score = compute_score(artifact)
    path = write_score(artifact, score)
    assert path.exists()
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["score"] == score.score
