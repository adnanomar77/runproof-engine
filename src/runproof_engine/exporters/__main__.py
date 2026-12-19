"""CLI: python -m runproof_engine.exporters ARTIFACT_DIR"""

from __future__ import annotations

import argparse

from .mlflow_export import export_to_mlflow


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="runproof-export-mlflow")
    parser.add_argument("artifact_dir")
    parser.add_argument("--experiment", default="runproof")
    parser.add_argument("--tracking-uri", default=None)
    args = parser.parse_args(argv)

    run_id = export_to_mlflow(
        args.artifact_dir,
        experiment_name=args.experiment,
        tracking_uri=args.tracking_uri,
    )
    print(f"Logged to MLflow run_id={run_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
