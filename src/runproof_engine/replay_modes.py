"""Replay modes and drift reporting."""

from __future__ import annotations

from enum import Enum


class ReplayMode(str, Enum):
    STRICT = "strict"
    TOLERANT = "tolerant"
    STRUCTURAL = "structural"


def drift_report(
    original_outputs: dict,
    replayed_outputs: dict,
    *,
    tolerance: float = 1e-6,
) -> dict:
    report: dict = {"identical": True, "fields": []}
    for key in sorted(set(original_outputs) | set(replayed_outputs)):
        v1 = original_outputs.get(key)
        v2 = replayed_outputs.get(key)
        if v1 == v2:
            continue
        drift = None
        if isinstance(v1, (int, float)) and isinstance(v2, (int, float)):
            drift = abs(v1 - v2)
            if drift <= tolerance:
                continue
        report["identical"] = False
        report["fields"].append({
            "field": key,
            "original": v1,
            "replayed": v2,
            "drift": drift,
        })
    return report
