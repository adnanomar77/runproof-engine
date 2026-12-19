"""Export a RunProof artifact directory to MLflow as verifiable artifacts."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def export_to_mlflow(
    artifact_dir: str | Path,
    *,
    experiment_name: str = "runproof",
    tracking_uri: str | None = None,
) -> str:
    import mlflow

    artifact_dir = Path(artifact_dir).resolve()
    manifest_path = artifact_dir / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"manifest.json not found in {artifact_dir}")

    manifest: dict[str, Any] = json.loads(manifest_path.read_text(encoding="utf-8"))
    run_meta = manifest.get("run", {})

    if tracking_uri:
        mlflow.set_tracking_uri(tracking_uri)
    mlflow.set_experiment(experiment_name)

    with mlflow.start_run() as active:
        mlflow.set_tags({
            "runproof.run_id": str(run_meta.get("run_id", "")),
            "runproof.status": str(run_meta.get("status", "")),
            "runproof.name": str(run_meta.get("name", "")),
        })

        for filename in ("manifest.json", "provenance.json"):
            path = artifact_dir / filename
            if path.exists():
                mlflow.log_artifact(str(path), artifact_path="runproof")

        env_lock = artifact_dir / "environment" / "environment.lock.json"
        if env_lock.exists():
            mlflow.log_artifact(str(env_lock), artifact_path="runproof/environment")

        for item in manifest.get("inputs", []):
            name = str(item.get("name", "unknown"))
            digest = str(item.get("fingerprint", ""))[:64]
            if digest:
                mlflow.log_param(f"input_{name}_fingerprint", digest)

        return active.info.run_id
