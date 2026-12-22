"""Causal diagnosis engine for RunProof manifest diffs.

Enhanced diagnosis returns, in addition to the primary cause:

- a ranked list of every divergent step (``causes``), ordered by position;
- the downstream impact (``downstream``): steps that run after the primary
  divergence and are therefore likely affected.

The original fields (``step_name``, ``category``, ``evidence``,
``suggestion``) are preserved for backward compatibility.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Cause:
    """One ranked candidate cause."""

    step_name: str
    category: str
    rank: int
    evidence: dict[str, Any] = field(default_factory=dict)
    suggestion: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "step_name": self.step_name,
            "category": self.category,
            "rank": self.rank,
            "evidence": self.evidence,
            "suggestion": self.suggestion,
        }


@dataclass
class DiagnosisResult:
    step_name: str
    category: str
    evidence: dict[str, Any] = field(default_factory=dict)
    suggestion: str = ""
    causes: list[Cause] = field(default_factory=list)
    downstream: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "step_name": self.step_name,
            "category": self.category,
            "evidence": self.evidence,
            "suggestion": self.suggestion,
            "causes": [cause.to_dict() for cause in self.causes],
            "downstream": list(self.downstream),
        }


def diagnose_manifests(left: dict[str, Any], right: dict[str, Any]) -> DiagnosisResult | None:
    """Return a ranked diagnosis of the first divergence between two runs."""
    left_steps = {s.get("name"): s for s in left.get("steps", [])}
    right_steps = {s.get("name"): s for s in right.get("steps", [])}

    # preserve manifest order for ranking
    ordered_names = [s.get("name") for s in left.get("steps", [])]

    causes: list[Cause] = []
    rank = 0
    primary_name: str | None = None
    primary_category = "unknown"
    primary_evidence: dict[str, Any] = {}

    for name in ordered_names:
        ev_a = left_steps.get(name)
        ev_b = right_steps.get(name)
        if ev_a is None or ev_b is None:
            continue
        if _step_equal(ev_a, ev_b):
            continue
        category = _classify(ev_a, ev_b)
        cause = Cause(
            step_name=str(name),
            category=category,
            rank=rank,
            evidence=_evidence(ev_a, ev_b),
            suggestion=_suggest(category),
        )
        causes.append(cause)
        if rank == 0:
            primary_name = str(name)
            primary_category = category
            primary_evidence = cause.evidence
        rank += 1

    if primary_name is None:
        return None

    # downstream: every step that appears after the primary divergence
    downstream: list[str] = []
    seen_primary = False
    for name in ordered_names:
        if name == primary_name:
            seen_primary = True
            continue
        if seen_primary and name in left_steps:
            downstream.append(str(name))

    return DiagnosisResult(
        step_name=primary_name,
        category=primary_category,
        evidence=primary_evidence,
        suggestion=_suggest(primary_category),
        causes=causes,
        downstream=downstream,
    )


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
