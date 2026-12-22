"""FastAPI application for the RunProof dashboard.

All handlers are read-only: they scan the run archive, render HTML with
server-side SVG charts, and expose a small JSON API for the front-end
command palette. Nothing in this module executes user code or mutates
artifacts.
"""

from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from starlette.requests import Request

from ..replay import load_run
from . import charts, data, render

STATIC_DIR = Path(__file__).parent / "static"


def _activity_last_days(summaries: list[data.RunSummary], days: int = 14) -> list[tuple[str, int]]:
    """Count runs per day over the last ``days`` days."""
    today = datetime.now(timezone.utc).date()
    day_counts: Counter[str] = Counter()
    for summary in summaries:
        if not summary.started_at:
            continue
        try:
            stamp = datetime.fromisoformat(summary.started_at.replace("Z", "+00:00")).date()
        except ValueError:
            continue
        if today - timedelta(days=days) <= stamp <= today:
            day_counts[stamp.isoformat()] += 1
    labels: list[tuple[str, int]] = []
    for offset in range(days - 1, -1, -1):
        day = today - timedelta(days=offset)
        labels.append((day.strftime("%m-%d"), day_counts.get(day.isoformat(), 0)))
    return labels


def _runs_table(summaries: list[data.RunSummary], root_path: str) -> str:
    if not summaries:
        return render.empty_state(
            "layers",
            "No runs yet",
            "Run a workflow with `runproof run` or `verified(...)` to see it here.",
        )
    rows: list[str] = []
    for summary in summaries:
        href = f"{root_path}/runs/{summary.name}/{summary.run_id}"
        rows.append(
            "<tr>"
            f'<td><a class="table__link" href="{render._e(href)}">'
            f"{render._e(summary.name)}</a></td>"
            f"<td>{render.badge(summary.status)}</td>"
            f'<td class="mono">{render._e(summary.run_id)}</td>'
            f'<td class="mono">{render.format_timestamp(summary.started_at)}</td>'
            f'<td class="mono">{render.format_duration(summary.duration_ms)}</td>'
            f'<td class="mono">{summary.step_count}</td>'
            f'<td class="mono">{summary.output_count}</td>'
            "</tr>"
        )
    return (
        '<div class="table-wrap"><table class="table">'
        "<thead><tr>"
        "<th>Name</th><th>Status</th><th>Run ID</th><th>Started</th>"
        "<th>Duration</th><th>Steps</th><th>Outputs</th>"
        "</tr></thead>"
        f"<tbody>{''.join(rows)}</tbody>"
        "</table></div>"
    )


def _overview_content(summaries: list[data.RunSummary], root_path: str) -> str:
    status_counts = charts.build_status_counts(s.status for s in summaries)
    total = len(summaries)
    verified = sum(v for k, v in status_counts.items() if k.startswith("verified"))
    failed = status_counts.get("failed", 0)
    total_steps = sum(s.step_count for s in summaries)

    stats = (
        '<div class="stat-grid">'
        + render.stat_card("Total runs", str(total), "in this archive")
        + render.stat_card("Verified", str(verified), f"{verified / total * 100:.0f}% of runs" if total else "")
        + render.stat_card("Failed", str(failed), "require attention")
        + render.stat_card("Total steps", str(total_steps), "across all runs")
        + "</div>"
    )

    legend_html = charts.status_legend(status_counts) or '<span class="muted">No data</span>'
    donut_card = render.card(
        "Status distribution",
        f'<div class="chart-row">{charts.status_donut(status_counts)}'
        f'<div>{legend_html}</div></div>',
    )

    activity_card = render.card(
        "Activity · last 14 days",
        charts.activity_bars(_activity_last_days(summaries)),
    )

    recent_card = render.card(
        "Recent runs",
        _runs_table(summaries[:10], root_path),
    )

    header = (
        '<div class="page-header"><div>'
        '<h1 class="page-header__title">Overview</h1>'
        '<p class="page-header__subtitle">A local, read-only view over your RunProof archive.</p>'
        "</div></div>"
    )

    return header + stats + donut_card + activity_card + recent_card


def _runs_content(summaries: list[data.RunSummary], root_path: str, query: str, status: str) -> str:
    filtered = summaries
    if query:
        needle = query.lower()
        filtered = [
            s for s in filtered
            if needle in s.name.lower()
            or needle in s.run_id.lower()
            or needle in s.status.lower()
        ]
    if status:
        filtered = [s for s in filtered if s.status == status]

    statuses = sorted({s.status for s in summaries})
    options = ['<option value="">All statuses</option>']
    for item in statuses:
        selected = " selected" if item == status else ""
        options.append(
            f'<option value="{render._e(item)}"{selected}>{render._e(item.replace("_", " "))}</option>'
        )
    form = (
        '<form class="row" method="get" action="{root}/runs">'
        f'<input class="palette__input" style="width:260px;border:1px solid var(--border);'
        f'border-radius:var(--radius-md);padding:8px 12px" name="q" '
        f'value="{render._e(query)}" placeholder="Search by name or run id">'
        f'<select class="button" name="status" style="padding:8px 12px">{"".join(options)}</select>'
        '<button class="button button--primary" type="submit">Filter</button>'
        "</form>"
    ).format(root=root_path)

    header = (
        '<div class="page-header"><div>'
        '<h1 class="page-header__title">Runs</h1>'
        f'<p class="page-header__subtitle">{len(filtered)} of {len(summaries)} runs</p>'
        "</div></div>"
    )
    return header + form + _runs_table(filtered, root_path)


def _proof_tab(summary: data.RunSummary, artifact_dir: Path) -> str:
    """Render the Proof tab: signature status, key id, and evidence score."""
    proof_path = artifact_dir / "proof.json"
    if not proof_path.exists():
        return render.empty_state(
            "alert",
            "No proof recorded",
            "Run `runproof sign <artifact>` to create proof.json, or `runproof score <artifact>` for the evidence score.",
        )

    try:
        proof = json.loads(proof_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return render.empty_state("alert", "Unreadable proof.json", "The proof file could not be parsed.")

    chain = proof.get("chain", []) or []
    rows = (
        '<div class="kv">'
        f'<div class="kv__key">Key ID</div><div class="kv__value mono">{render._e(str(proof.get("key_id", "—")))}</div>'
        f'<div class="kv__key">Algorithm</div><div class="kv__value mono">{render._e(str(proof.get("algorithm", "—")))}</div>'
        f'<div class="kv__key">Created</div><div class="kv__value mono">{render._e(str(proof.get("created_at", "—")))}</div>'
        f'<div class="kv__key">Chain root</div><div class="kv__value mono">{render._e(str(proof.get("chain_root", "—")))}</div>'
        f'<div class="kv__key">Manifest SHA-256</div><div class="kv__value mono">{render._e(str(proof.get("manifest_sha256", "—")))}</div>'
        f'<div class="kv__key">Covered files</div><div class="kv__value mono">{len(chain)}</div>'
        f'<div class="kv__key">Signature</div><div class="kv__value mono">{render._e(str(proof.get("signature", "—"))[:24])}…</div>'
        "</div>"
    )

    score_html = ""
    if summary.evidence_score is not None:
        score_html = render.card(
            f"Evidence Completeness · {summary.evidence_score}/100 ({summary.evidence_grade})",
            '<p class="muted">Measures how complete the recorded evidence is; not a probability that a result is correct.</p>',
        )
    else:
        score_html = render.card(
            "Evidence Completeness",
            '<p class="muted">No evidence_score.json recorded. Run <span class="mono">runproof score &lt;artifact&gt; --write</span>.</p>',
        )

    return render.card("Proof", rows) + score_html


def _run_detail_content(
    loaded,
    summary: data.RunSummary,
    name: str,
    run_id: str,
    root_path: str,
    tab: str = "overview",
) -> str:
    manifest = loaded.manifest
    tabs = [
        ("overview", "Overview"),
        ("steps", "Steps"),
        ("io", "Inputs & Outputs"),
        ("checks", "Checks"),
        ("environment", "Environment"),
        ("provenance", "Provenance"),
        ("proof", "Proof"),
    ]
    tab_links = "".join(
        f'<a class="tab{" tab--active" if key == tab else ""}" '
        f'href="{root_path}/runs/{render._e(name)}/{render._e(run_id)}?tab={key}">'
        f"{render._e(label)}</a>"
        for key, label in tabs
    )

    def _json_block(value) -> str:
        text_block = json.dumps(value, indent=2, ensure_ascii=False, default=str)
        return f'<pre class="diff mono">{render._e(text_block)}</pre>'

    steps = manifest.get("steps", []) or []
    inputs = manifest.get("inputs", []) or []
    outputs = manifest.get("outputs", []) or []
    checks = manifest.get("checks", []) or []

    if tab == "steps":
        if steps:
            items: list[str] = []
            for step in steps:
                step_name = str(step.get("name", "step"))
                duration = step.get("duration_ms")
                step_status = str(step.get("status", "completed"))
                items.append(
                    '<li class="step">'
                    '<div class="step__dot"></div>'
                    f'<div><div class="step__name">{render._e(step_name)}</div>'
                    f'<div class="step__meta">{render._e(step_status)}</div></div>'
                    f'<div class="step__duration">{render.format_duration(duration)}</div>'
                    "</li>"
                )
            body = render.card("Steps", f'<ul class="steps">{"".join(items)}</ul>')
        else:
            body = render.card("Steps", '<p class="muted">No steps recorded in this run.</p>')
    elif tab == "io":
        io_html = (
            '<div class="grid-2">'
            f'<div><h3 class="card__title">Inputs · {len(inputs)}</h3>{_json_block(inputs)}</div>'
            f'<div><h3 class="card__title">Outputs · {len(outputs)}</h3>{_json_block(outputs)}</div>'
            "</div>"
        )
        body = render.card("Inputs & Outputs", io_html)
    elif tab == "checks":
        checks_html = _json_block(checks) if checks else '<p class="muted">No checks recorded.</p>'
        body = render.card(f"Checks · {len(checks)}", checks_html)
    elif tab == "environment":
        env = manifest.get("environment", {}) or {}
        body = render.card("Environment", _json_block(env))
    elif tab == "provenance":
        provenance: object = {}
        provenance_path = Path(summary.artifact_dir) / "provenance.json"
        if provenance_path.exists():
            try:
                provenance = json.loads(provenance_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                provenance = {"error": "unreadable provenance.json"}
        body = render.card("Provenance", _json_block(provenance))
    elif tab == "proof":
        body = _proof_tab(summary, Path(summary.artifact_dir))
    else:
        body = render.card(
            "Overview",
            '<div class="kv">'
            f'<div class="kv__key">Status</div><div class="kv__value">{render.badge(summary.status)}</div>'
            f'<div class="kv__key">Name</div><div class="kv__value">{render._e(summary.name)}</div>'
            f'<div class="kv__key">Run ID</div><div class="kv__value mono">{render._e(summary.run_id)}</div>'
            f'<div class="kv__key">Started</div><div class="kv__value mono">{render.format_timestamp(summary.started_at)}</div>'
            f'<div class="kv__key">Finished</div><div class="kv__value mono">{render.format_timestamp(summary.finished_at)}</div>'
            f'<div class="kv__key">Duration</div><div class="kv__value mono">{render.format_duration(summary.duration_ms)}</div>'
            f'<div class="kv__key">Error</div><div class="kv__value">{render._e(str(summary.error)) if summary.error else "—"}</div>'
            "</div>",
        )

    header = (
        '<div class="page-header"><div>'
        f'<h1 class="page-header__title">{render._e(name)}</h1>'
        f'<p class="page-header__subtitle mono">{render._e(run_id)} · {render._e(summary.artifact_dir)}</p>'
        "</div>"
        f'<div class="row">{render.copy_button(summary.artifact_dir, "Copy path")}</div>'
        "</div>"
    )
    return header + f'<div class="tabs">{tab_links}</div>' + body


def _compare_content(summaries: list[data.RunSummary], root: Path, root_path: str, left: str, right: str) -> str:
    def _select(selected: str) -> str:
        options = ['<option value="">Select a run…</option>']
        for summary in summaries:
            value = f"{summary.name}/{summary.run_id}"
            sel = " selected" if value == selected else ""
            label = f"{summary.name} · {summary.run_id[:12]} · {summary.status}"
            options.append(
                f'<option value="{render._e(value)}"{sel}>{render._e(label)}</option>'
            )
        return "".join(options)

    form = (
        f'<form class="row" method="get" action="{root_path}/compare">'
        f'<select class="button" name="left" style="padding:8px 12px">{_select(left)}</select>'
        f'<span class="muted">vs</span>'
        f'<select class="button" name="right" style="padding:8px 12px">{_select(right)}</select>'
        '<button class="button button--primary" type="submit">Compare</button>'
        "</form>"
    )

    header = (
        '<div class="page-header"><div>'
        '<h1 class="page-header__title">Compare</h1>'
        '<p class="page-header__subtitle">Pick two runs to inspect explainable diffs and root-cause diagnosis.</p>'
        "</div></div>"
    )

    body = form
    if left and right and "/" in left and "/" in right:
        left_name, left_id = left.split("/", 1)
        right_name, right_id = right.split("/", 1)
        left_path = data.find_run(root, left_name, left_id)
        right_path = data.find_run(root, right_name, right_id)
        if left_path is None or right_path is None:
            body += render.empty_state("alert", "Run not found", "One of the selected runs could not be located.")
            return header + body
        left_loaded = load_run(left_path)
        right_loaded = load_run(right_path)
        comparison = left_loaded.diff(right_loaded)
        diff_text = json.dumps(comparison.to_dict(), indent=2, ensure_ascii=False, default=str)
        from ..diagnostics.engine import diagnose_manifests

        diagnosis = diagnose_manifests(left_loaded.manifest, right_loaded.manifest)
        diag_html = ""
        if diagnosis is not None:
            diag_html = (
                f'<div class="diag diag--{render._e(diagnosis.category)}">'
                f'<div class="diag__step">Root cause candidate: {render._e(diagnosis.step_name)}</div>'
                f'<div class="diag__category">Category: {render._e(diagnosis.category)}</div>'
                f'<div class="diag__suggestion">{render._e(diagnosis.suggestion)}</div>'
                "</div>"
            )
        else:
            diag_html = render.empty_state(
                "check", "No diagnostic difference", "The manifests appear equivalent at the step level."
            )
        body += diag_html + render.card(
            "Explainable diff",
            f'<pre class="diff mono">{render._e(diff_text)}</pre>',
        )
    return header + body


def create_app(root: Path, *, root_path: str = "") -> FastAPI:
    """Create the FastAPI app bound to ``root``."""
    root = root.expanduser().resolve()
    app = FastAPI(title="RunProof Dashboard", docs_url=None, redoc_url=None)
    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=["127.0.0.1", "localhost", "testserver"],
    )

    @app.middleware("http")
    async def _security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
            "script-src 'self'; base-uri 'none'; frame-ancestors 'none'"
        )
        return response

    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/", response_class=HTMLResponse)
    def overview() -> HTMLResponse:
        summaries = data.scan_runs(root)
        content = _overview_content(summaries, root_path)
        return HTMLResponse(
            render.base_page(
                title="Overview",
                active="overview",
                content=content,
                root_path=root_path,
                runs_summary=[s.to_dict() for s in summaries],
            )
        )

    @app.get("/runs", response_class=HTMLResponse)
    def runs_page(q: str = "", status: str = "") -> HTMLResponse:
        summaries = data.scan_runs(root)
        content = _runs_content(summaries, root_path, q, status)
        return HTMLResponse(
            render.base_page(
                title="Runs",
                active="runs",
                content=content,
                root_path=root_path,
                runs_summary=[s.to_dict() for s in summaries],
            )
        )

    @app.get("/runs/{name}/{run_id}", response_class=HTMLResponse)
    def run_detail(name: str, run_id: str, tab: str = "overview") -> HTMLResponse:
        artifact = data.find_run(root, name, run_id)
        if artifact is None:
            raise HTTPException(status_code=404, detail="run not found")
        manifest = data.load_manifest(artifact / data.MANIFEST_FILENAME)
        summary = data.summarize(manifest, artifact)
        loaded = load_run(artifact)
        content = _run_detail_content(loaded, summary, name, run_id, root_path, tab)
        return HTMLResponse(
            render.base_page(
                title=f"{summary.name} · {summary.run_id}",
                active="runs",
                content=content,
                root_path=root_path,
                runs_summary=[summary.to_dict()],
            )
        )

    @app.get("/compare", response_class=HTMLResponse)
    def compare_page(left: str = "", right: str = "") -> HTMLResponse:
        summaries = data.scan_runs(root)
        content = _compare_content(summaries, root, root_path, left, right)
        return HTMLResponse(
            render.base_page(
                title="Compare",
                active="compare",
                content=content,
                root_path=root_path,
                runs_summary=[s.to_dict() for s in summaries],
            )
        )

    @app.get("/api/runs")
    def api_runs() -> list[dict]:
        return [s.to_dict() for s in data.scan_runs(root)]

    @app.get("/api/run/{name}/{run_id}")
    def api_run(name: str, run_id: str) -> dict:
        artifact = data.find_run(root, name, run_id)
        if artifact is None:
            raise HTTPException(status_code=404, detail="run not found")
        return data.load_manifest(artifact / data.MANIFEST_FILENAME)

    @app.get("/api/compare/{a_name}/{a_id}/{b_name}/{b_id}")
    def api_compare(a_name: str, a_id: str, b_name: str, b_id: str) -> dict:
        a_path = data.find_run(root, a_name, a_id)
        b_path = data.find_run(root, b_name, b_id)
        if a_path is None or b_path is None:
            raise HTTPException(status_code=404, detail="run not found")
        left_loaded = load_run(a_path)
        right_loaded = load_run(b_path)
        comparison = left_loaded.diff(right_loaded)
        from ..diagnostics.engine import diagnose_manifests

        diagnosis = diagnose_manifests(left_loaded.manifest, right_loaded.manifest)
        return {
            "diff": comparison.to_dict(),
            "diagnosis": None
            if diagnosis is None
            else {
                "step": diagnosis.step_name,
                "category": diagnosis.category,
                "suggestion": diagnosis.suggestion,
                "evidence": diagnosis.evidence,
            },
        }

    return app
