from pathlib import Path

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx2")

from fastapi.testclient import TestClient

from runproof_engine.dashboard import charts, data
from runproof_engine.dashboard.app import create_app


def _make_manifest(name: str, run_id: str, status: str = "verified") -> dict:
    return {
        "run": {
            "name": name,
            "run_id": run_id,
            "status": status,
            "started_at": "2026-12-18T10:00:00Z",
            "finished_at": "2026-12-18T10:00:02Z",
            "error": None,
        },
        "steps": [{"name": "step_one", "status": "completed", "duration_ms": 12.0}],
        "inputs": [],
        "outputs": [{"name": "result"}],
        "checks": [],
        "environment": {"python": "3.12"},
    }


def _write_run(root: Path, name: str, run_id: str, status: str = "verified") -> Path:
    import json

    artifact = root / name / run_id
    artifact.mkdir(parents=True)
    (artifact / "manifest.json").write_text(
        json.dumps(_make_manifest(name, run_id, status)), encoding="utf-8"
    )
    (artifact / "provenance.json").write_text("{}", encoding="utf-8")
    return artifact


def test_scan_runs_returns_sorted_summaries(tmp_path):
    _write_run(tmp_path, "alpha", "run1")
    _write_run(tmp_path, "beta", "run2", status="failed")
    summaries = data.scan_runs(tmp_path)
    assert len(summaries) == 2
    names = {s.name for s in summaries}
    assert names == {"alpha", "beta"}


def test_scan_runs_skips_corrupted_manifest(tmp_path):
    _write_run(tmp_path, "alpha", "run1")
    broken = tmp_path / "broken" / "run_bad"
    broken.mkdir(parents=True)
    (broken / "manifest.json").write_text("not json", encoding="utf-8")
    summaries = data.scan_runs(tmp_path)
    assert len(summaries) == 1


def test_find_run_locates_artifact(tmp_path):
    _write_run(tmp_path, "alpha", "run1")
    found = data.find_run(tmp_path, "alpha", "run1")
    assert found is not None
    assert found.name == "run1"
    assert data.find_run(tmp_path, "alpha", "missing") is None


def test_status_donut_renders_svg():
    svg = charts.status_donut({"verified": 3, "failed": 1})
    assert svg.startswith("<svg")
    assert "donut__segment" in svg
    assert ">4<" in svg


def test_status_donut_empty():
    svg = charts.status_donut({})
    assert "donut--empty" in svg


def test_activity_bars_renders_bars():
    svg = charts.activity_bars([("12-01", 2), ("12-02", 5)])
    assert svg.startswith("<svg")
    assert "bars__bar" in svg


def test_overview_route_renders(tmp_path):
    _write_run(tmp_path, "alpha", "run1")
    app = create_app(tmp_path)
    client = TestClient(app)
    response = client.get("/")
    assert response.status_code == 200
    assert "Overview" in response.text
    assert "alpha" in response.text


def test_runs_route_filters_by_status(tmp_path):
    _write_run(tmp_path, "alpha", "run1", status="verified")
    _write_run(tmp_path, "beta", "run2", status="failed")
    app = create_app(tmp_path)
    client = TestClient(app)
    response = client.get("/runs?status=failed")
    assert response.status_code == 200
    assert "1 of 2 runs" in response.text
    assert "beta" in response.text


def test_run_detail_route(tmp_path):
    _write_run(tmp_path, "alpha", "run1")
    app = create_app(tmp_path)
    client = TestClient(app)
    response = client.get("/runs/alpha/run1")
    assert response.status_code == 200
    assert "alpha" in response.text


def test_run_detail_missing_returns_404(tmp_path):
    app = create_app(tmp_path)
    client = TestClient(app)
    response = client.get("/runs/nope/missing")
    assert response.status_code == 404


def test_api_runs_returns_json(tmp_path):
    _write_run(tmp_path, "alpha", "run1")
    app = create_app(tmp_path)
    client = TestClient(app)
    response = client.get("/api/runs")
    assert response.status_code == 200
    payload = response.json()
    assert len(payload) == 1
    assert payload[0]["name"] == "alpha"


def test_static_assets_served(tmp_path):
    app = create_app(tmp_path)
    client = TestClient(app)
    css = client.get("/static/dashboard.css")
    js = client.get("/static/dashboard.js")
    assert css.status_code == 200
    assert js.status_code == 200


def test_run_detail_tabs_show_single_section(tmp_path):
    _write_run(tmp_path, "alpha", "run1")
    app = create_app(tmp_path)
    client = TestClient(app)
    steps = client.get("/runs/alpha/run1?tab=steps")
    assert steps.status_code == 200
    assert "step_one" in steps.text
    assert "Environment" not in steps.text.split("tabs")[0]

    overview = client.get("/runs/alpha/run1?tab=overview")
    assert overview.status_code == 200
    assert "tab--active" in overview.text


def test_compare_route_renders_with_two_runs(tmp_path):
    _write_run(tmp_path, "alpha", "run1")
    _write_run(tmp_path, "beta", "run2")
    app = create_app(tmp_path)
    client = TestClient(app)
    response = client.get("/compare?left=alpha/run1&right=beta/run2")
    assert response.status_code == 200
    assert "Explainable diff" in response.text


def test_find_run_rejects_path_traversal(tmp_path):
    _write_run(tmp_path, "alpha", "run1")
    assert data.find_run(tmp_path, "..", "..") is None
    assert data.find_run(tmp_path, "..", "alpha") is None
    assert data.find_run(tmp_path, "alpha", "..") is None
    assert data.find_run(tmp_path, "..\\outside", "run1") is None
    assert data.find_run(tmp_path, str(tmp_path.parent), "run1") is None


def test_find_run_accepts_normal_names(tmp_path):
    _write_run(tmp_path, "alpha", "run1")
    found = data.find_run(tmp_path, "alpha", "run1")
    assert found is not None
    assert found.name == "run1"


def test_security_headers_present(tmp_path):
    app = create_app(tmp_path)
    client = TestClient(app)
    response = client.get("/")
    assert response.status_code == 200
    assert response.headers.get("X-Content-Type-Options") == "nosniff"
    assert response.headers.get("X-Frame-Options") == "DENY"
    assert response.headers.get("Referrer-Policy") == "no-referrer"
    assert "default-src 'self'" in response.headers.get("Content-Security-Policy", "")


def test_trusted_host_rejects_unknown_host(tmp_path):
    app = create_app(tmp_path)
    client = TestClient(app)
    response = client.get("/", headers={"host": "evil.example.com"})
    assert response.status_code == 400


def test_trusted_host_accepts_localhost(tmp_path):
    app = create_app(tmp_path)
    client = TestClient(app)
    response = client.get("/", headers={"host": "localhost"})
    assert response.status_code == 200


def test_run_detail_proof_tab_shows_key_id(tmp_path):
    import json as _json

    from runproof_engine.proof import create_proof, generate_keypair, write_proof

    _write_run(tmp_path, "alpha", "run1")
    artifact = tmp_path / "alpha" / "run1"
    pair = generate_keypair()
    write_proof(artifact, create_proof(artifact, pair))

    app = create_app(tmp_path)
    client = TestClient(app)
    response = client.get("/runs/alpha/run1?tab=proof")
    assert response.status_code == 200
    assert "Key ID" in response.text
    assert "Chain root" in response.text
    assert "Covered files" in response.text
    proof = _json.loads((artifact / "proof.json").read_text(encoding="utf-8"))
    assert proof["key_id"] in response.text


def test_run_detail_proof_tab_without_proof_shows_empty_state(tmp_path):
    _write_run(tmp_path, "alpha", "run1")
    app = create_app(tmp_path)
    client = TestClient(app)
    response = client.get("/runs/alpha/run1?tab=proof")
    assert response.status_code == 200
    assert "No proof recorded" in response.text


def test_concurrent_requests_are_safe(tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    _write_run(tmp_path, "alpha", "run1")
    _write_run(tmp_path, "beta", "run2", status="failed")
    app = create_app(tmp_path)
    client = TestClient(app)

    urls = ["/", "/runs", "/compare", "/api/runs"]

    def fetch(index):
        return client.get(urls[index % len(urls)]).status_code

    with ThreadPoolExecutor(max_workers=8) as pool:
        statuses = list(pool.map(fetch, range(40)))

    assert all(code == 200 for code in statuses)


def test_concurrent_scans_do_not_corrupt_state(tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    for i in range(10):
        _write_run(tmp_path, f"run{i}", f"id{i}")

    def scan(_):
        return len(data.scan_runs(tmp_path))

    with ThreadPoolExecutor(max_workers=6) as pool:
        counts = list(pool.map(scan, range(30)))

    assert all(count == 10 for count in counts)
