"""Causal diagnosis engine for RunProof manifest diffs."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class DiagnosisResult:
    step_name: str
    category: str
    evidence: dict[str, Any] = field(default_factory=dict)
    suggestion: str = ""


def diagnose_manifests(left: dict[str, Any], right: dict[str, Any]) -> DiagnosisResult | None:
    left_steps = {s.get("name"): s for s in left.get("steps", [])}
    right_steps = {s.get("name"): s for s in right.get("steps", [])}

    for name, ev_a in left_steps.items():
        if name not in right_steps:
            continue
        ev_b = right_steps[name]
        if _step_equal(ev_a, ev_b):
            continue
        category = _classify(ev_a, ev_b)
        return DiagnosisResult(
            step_name=name,
            category=category,
            evidence=_evidence(ev_a, ev_b),
            suggestion=_suggest(category),
        )
    return None


def _input_fingerprints(step: dict) -> list[str]:
    return [str(item.get("fingerprint", "")) for item in step.get("inputs", [])]


def _code_hash(step: dict) -> str:
    return str(step.get("function", {}).get("source_sha256", ""))


def _step_equal(a: dict, b: dict) -> bool:
    return (
        _input_fingerprints(a) == _input_fingerprints(b)
        and _code_hash(a) == _code_hash(b)
    )


def _classify(a: dict, b: dict) -> str:
    if _input_fingerprints(a) != _input_fingerprints(b):
        return "input"
    if _code_hash(a) != _code_hash(b):
        return "code"
    return "environment"


def _evidence(a: dict, b: dict) -> dict:
    return {
        "left": {"inputs": _input_fingerprints(a), "code_sha256": _code_hash(a)},
        "right": {"inputs": _input_fingerprints(b), "code_sha256": _code_hash(b)},
    }


def _suggest(category: str) -> str:
    return {
        "input": "Compare input values between the two runs; pin the original inputs if needed.",
        "code": "Review code changes in this step; use git diff to verify.",
        "environment": "Compare environment.lock.json between the two runs; a package may have changed.",
        "unknown": "Unclassified difference; inspect trace events for this step manually.",
    }.get(category, "")
