"""Data access layer for the RunProof dashboard.

This module is deliberately the only place that touches the filesystem
for reading artifacts. The FastAPI app and the HTML/JS front-end consume
its output, so that the dashboard remains a pure read-only view over the
existing run archive.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

MANIFEST_FILENAME = "manifest.json"


@dataclass(frozen=True)
class RunSummary:
    """Compact representation of a run, safe to send to the dashboard."""

    name: str
    run_id: str
    status: str
    artifact_dir: str
    started_at: str | None
    finished_at: str | None
    duration_ms: float | None
    step_count: int
    output_count: int
    check_count: int
    error: str | None
    has_provenance: bool
    has_integrity: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "run_id": self.run_id,
            "status": self.status,
            "artifact_dir": self.artifact_dir,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "duration_ms": self.duration_ms,
            "step_count": self.step_count,
            "output_count": self.output_count,
            "check_count": self.check_count,
            "error": self.error,
            "has_provenance": self.has_provenance,
            "has_integrity": self.has_integrity,
        }


def _duration_ms(started_at: str | None, finished_at: str | None) -> float | None:
    if not started_at or not finished_at:
        return None
    try:
        start = datetime.fromisoformat(started_at.replace("Z", "+00:00"))
        end = datetime.fromisoformat(finished_at.replace("Z", "+00:00"))
        return round((end - start).total_seconds() * 1000, 2)
    except (ValueError, TypeError):
        return None


def load_manifest(manifest_path: Path) -> dict[str, Any]:
    """Load and parse a manifest.json file."""
    with manifest_path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise TypeError(f"manifest root must be an object: {manifest_path}")
    return data


def summarize(manifest: dict[str, Any], artifact_dir: Path) -> RunSummary:
    """Build a RunSummary from a parsed manifest and its on-disk location."""
    run_info = manifest.get("run", {}) or {}
    return RunSummary(
        name=str(run_info.get("name", artifact_dir.parent.name)),
        run_id=str(run_info.get("run_id", artifact_dir.name)),
        status=str(run_info.get("status", "unknown")),
        artifact_dir=str(artifact_dir),
        started_at=run_info.get("started_at"),
        finished_at=run_info.get("finished_at"),
        duration_ms=_duration_ms(run_info.get("started_at"), run_info.get("finished_at")),
        step_count=len(manifest.get("steps", []) or []),
        output_count=len(manifest.get("outputs", []) or []),
        check_count=len(manifest.get("checks", []) or []),
        error=run_info.get("error"),
        has_provenance=(artifact_dir / "provenance.json").exists(),
        has_integrity=(artifact_dir / "integrity.json").exists(),
    )


def scan_runs(root: Path) -> list[RunSummary]:
    """Walk ``root`` and return a summary for every artifact directory.

    Artifacts are identified by the presence of ``manifest.json``. Broken
    manifests are skipped silently so that one corrupted artifact does not
    make the whole dashboard unusable.
    """
    root = root.expanduser().resolve()
    if not root.exists():
        return []
    summaries: list[RunSummary] = []
    for manifest_path in sorted(root.rglob(MANIFEST_FILENAME)):
        try:
            manifest = load_manifest(manifest_path)
            summaries.append(summarize(manifest, manifest_path.parent))
        except (OSError, ValueError, json.JSONDecodeError):
            continue
    summaries.sort(key=lambda s: s.started_at or "", reverse=True)
    return summaries


def find_run(root: Path, name: str, run_id: str) -> Path | None:
    """Locate a run's artifact directory by (name, run_id).

    Both ``name`` and ``run_id`` come from URL path parameters and are treated
    as untrusted input. The resolved candidate must stay inside ``root``;
    anything that escapes via ``..`` or an absolute segment is rejected.
    """
    root = root.expanduser().resolve()
    try:
        candidate = (root / name / run_id).resolve()
    except (OSError, ValueError):
        return None
    if not candidate.is_relative_to(root):
        return None
    if (candidate / MANIFEST_FILENAME).exists():
        return candidate
    for manifest_path in root.rglob(MANIFEST_FILENAME):
        try:
            resolved = manifest_path.resolve()
        except (OSError, ValueError):
            continue
        if not resolved.is_relative_to(root):
            continue
        if manifest_path.parent.name == run_id:
            return manifest_path.parent
    return None

