import pytest
from pathlib import Path
import json

mlflow = pytest.importorskip("mlflow")


def test_export_requires_manifest(tmp_path):
    from runproof_engine.exporters.mlflow_export import export_to_mlflow
    with pytest.raises(FileNotFoundError):
        export_to_mlflow(tmp_path)


def test_export_uploads_artifacts(tmp_path, monkeypatch):
    from runproof_engine.exporters import mlflow_export

    artifact_dir = tmp_path / "run"
    artifact_dir.mkdir()
    (artifact_dir / "manifest.json").write_text(json.dumps({
        "run": {"run_id": "abc", "status": "verified", "name": "demo"},
        "inputs": [{"name": "sales", "fingerprint": "deadbeef" * 8}],
    }), encoding="utf-8")
    (artifact_dir / "provenance.json").write_text("{}", encoding="utf-8")

    logged = {"tags": {}, "params": {}, "artifacts": []}

    class FakeRun:
        class info:
            run_id = "fake-mlflow-id"

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(mlflow, "set_tracking_uri", lambda *a, **k: None)
    monkeypatch.setattr(mlflow, "set_experiment", lambda *a, **k: None)
    monkeypatch.setattr(mlflow, "start_run", lambda *a, **k: FakeRun())
    monkeypatch.setattr(mlflow, "set_tags", lambda d: logged["tags"].update(d))
    monkeypatch.setattr(mlflow, "log_artifact", lambda p, artifact_path=None: logged["artifacts"].append(p))
    monkeypatch.setattr(mlflow, "log_param", lambda k, v: logged["params"].__setitem__(k, v))

    run_id = mlflow_export.export_to_mlflow(artifact_dir)
    assert run_id == "fake-mlflow-id"
    assert logged["tags"]["runproof.run_id"] == "abc"
    assert logged["params"]["input_sales_fingerprint"].startswith("deadbeef")
    assert any("manifest.json" in p for p in logged["artifacts"])
