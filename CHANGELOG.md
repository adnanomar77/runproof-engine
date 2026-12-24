# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.4.3] - 2026-12-25

### Fixed

- `dashboard.data.find_run` now rejects any `name` or `run_id` containing a
  path separator (`/` or `\`), `.`/`..`, or a drive prefix, on every
  platform. Previously a Windows-style input like `..\outside` was treated
  as a literal folder name on Linux and could fall back to a `run_id` match,
  causing the path-traversal test to fail on Linux CI.

### CI

- The test matrix installs the `dashboard` extra and `httpx2` so the
  dashboard tests actually run in CI (previously they were skipped).

## [0.4.2] - 2026-12-23

### Fixed

- `runproof score --write` no longer invalidates an existing proof. The
  derived `evidence_score.json` file is now excluded from the hash chain
  coverage check, alongside `proof.json` itself, in both `verify_artifact`
  and the standalone verifier. Any other unexpected file still breaks the
  chain.

## [0.4.1] - 2026-12-23

### Fixed

- README: replaced the HTML-centered logo block with standard Markdown image
  syntax so PyPI's `readme_renderer` keeps the logo when rendering the project
  page. 0.4.0's HTML block was stripped by PyPI (logo and DOI badge were not
  visible on the PyPI project page).

## [0.4.0] - 2026-12-22

### Added

- **Proof Integrity** (`runproof_engine.proof`): Ed25519 signing, ordered hash
  chain, and an independent verifier for run artifacts.
  - `runproof sign <artifact>` writes `proof.json` signed with the key in
    `~/.runproof/keys/` (override with `RUNPROOF_KEY_DIR`).
  - `runproof verify-proof <artifact> --public-key <pem>` verifies a proof
    against a trusted public key. Verification without a trusted key is
    refused by design.
  - `runproof score <artifact>` computes an Evidence Completeness Score
    (0–100, grades A–F) with per-criterion findings. It measures evidence
    completeness, not the correctness of a result.
  - `standalone_verify.py` verifies a proof with only Python and
    `cryptography`, without importing `runproof_engine`.
  - `proof.json` carries `key_id` (16-char SHA-256 prefix of the public key),
    `chain_root`, and `manifest_sha256`.
- **Local dashboard** (`runproof_engine.dashboard`): read-only web UI over the
  run archive, fully offline.
  - `runproof dashboard --root runs` serves Overview, Runs, Run detail (tabbed),
    and Compare pages on `127.0.0.1:8765`.
  - Server-side SVG charts (status donut, activity bars); no external assets or
    CDN.
  - Command palette (`Ctrl+K`), dark/light theme toggle, copy-path buttons.
  - Extra: `pip install "runproof-engine[dashboard]"`.
- Dashboard: new **Proof** tab in run detail showing `key_id`, algorithm,
  created timestamp, chain root, manifest SHA-256, covered file count, and the
  evidence score grade when `evidence_score.json` is present.
- Diagnostics: `diagnose_manifests` now returns a ranked `causes` list (all
  divergent steps, ordered) and a `downstream` list (steps after the primary
  divergence). `runproof diagnose` prints both in text mode and includes them
  in `--json` via `DiagnosisResult.to_dict()`. Original fields are preserved.
- Key lifecycle: `runproof init` (create or show the signing key pair and
  `key_id`), `runproof rotate` (generate a new pair and append the previous
  `key_id` to `revoked.json`), and `--revoked <revoked.json>` on
  `verify-proof` so artifacts signed with a revoked key are rejected.
- Dashboard concurrency tests (parallel requests and parallel archive scans).
- README: added the project logo and rewrote "Project status" to state
  0.4.0 is production-ready within its scope (not a prototype, not a sandbox,
  not SLSA).
- New extras: `dashboard`, `proof`.

### Security

- The hash chain now covers **every file** in the artifact directory except
  `proof.json`. Files added after signing are reported as errors.
- `find_run` rejects path traversal (`..`, absolute segments) with
  `Path.is_relative_to(root)` (CWE-22).
- Dashboard sends a strict Content-Security-Policy plus `nosniff`,
  `X-Frame-Options: DENY`, and `Referrer-Policy: no-referrer`.
- Dashboard restricts the `Host` header with `TrustedHostMiddleware`.
- Binding the dashboard to a non-loopback host now requires
  `--allow-non-local` and prints an explicit warning (no authentication).
- Documented accepted risk: CVE-2026-137940 (Pillow 13.0.0) reaches development
  environments transitively; no fix is available on PyPI yet. See
  `SECURITY.md`.

### Changed

- `verify_artifact` requires a trusted public key by default
  (`require_trusted_key=True`); pass `require_trusted_key=False` to opt into the
  weaker internal-consistency check.
- `score` takes an optional `public_key_pem`; the proof bonus is described as
  trusted or untrusted accordingly.
- CI installs the `proof` extra so proof tests run on every Python version and
  OS in the matrix.

### Documentation

- New: `SECURITY.md`, `THREAT_MODEL.md`, this changelog.
- README: local dashboard section.

## [0.3.0] - 2026-12-19

### Added

- `runproof diagnose <left> <right>` — causal diagnosis between two runs.
- `runproof export-mlflow <artifact>` — upload artifacts and input fingerprints
  to MLflow.
- `runproof replay-docker <artifact> -- <command>` — isolated Docker replay with
  networking disabled by default.
- `runproof_engine.replay_modes` — `ReplayMode` and `drift_report`.

## 0.2.0 — automatic observation and boundary-aware replay

### Added

- Added `auto_run` and `AutoCapture` for automatic Python call/return/exception observation.
- Added `sys.monitoring` support on Python 3.12+ with a `sys.settrace` fallback for Python 3.10 and 3.11.
- Added bounded runtime audit observation for selected file, process, and socket events.
- Added adapter contracts and real-library adapters for pandas, Polars, SQLite, SQLAlchemy, psycopg, requests, HTTPX, subprocess, Jupyter/nbclient, Boto3, Torch, and joblib when the optional dependencies are installed.
- Added a standard-library `urllib` adapter with URL query redaction and an HTTP/HTTPS allowlist.
- Added automatic output capture through `capture_outputs` and CLI `--capture-output`.
- Added CLI `run` for observing a complete Python script and CLI `replay` for user-controlled re-execution and comparison.
- Added provenance graphs connecting runs, inputs, steps, outputs, checks, observations, and evidence boundaries.
- Added environment lock artifacts, environment comparison, and an approval-required reconstruction plan that never installs packages silently.
- Added dependency-free W3C `traceparent`-compatible distributed tracing with parent-child spans stored in run artifacts.
- Added `verified_with_boundaries` status and explicit evidence-boundary records for databases, networks, subprocesses, notebooks, cloud services, and native runtime state.
- Extended Explainable Diff to compare observations, boundaries, execution signatures, environment metadata, and causal candidates marked as inference.
- Added Hypothesis fuzz tests, Bandit security scanning, dependency-audit and capture-performance quality gates.
- Added GitHub Actions compatibility coverage for Python 3.10–3.14 on Ubuntu, macOS, and Windows, plus package build validation.
- Added an OIDC Trusted Publishing release workflow for PyPI using the dedicated GitHub Actions `release` environment.

### Verification

- 33 local tests pass, including real local integration tests for pandas, Polars, SQLite, SQLAlchemy with SQLite, requests, HTTPX sync/async, subprocess, Jupyter/nbclient, joblib, tracing, fuzzing, and replay behavior.
- `ruff check src tests`, `compileall`, and `bandit -r src -ll` pass locally; Bandit reports `No issues identified`.
- The 0.2.0 sdist and wheel build successfully and both pass `twine check`.
- A clean virtual environment installed the built 0.2.0 wheel, imported `runproof_engine.__version__ == "0.2.0"`, and verified a smoke run against the repository's real `README.md`.
- The final public release must pass the remote CI workflow and an independent installation from PyPI before it is considered published.

### Evidence boundaries

These integrations are implemented but were not tested end-to-end against a live PostgreSQL server, cloud credentials/object-storage service, or a Torch-native runtime in this release session. External services, mutable databases, subprocess side effects, notebook kernels, native extensions, hardware, and changing data remain explicit evidence boundaries rather than claims of universal deterministic replay. RunProof is not a sandbox, code generator, replacement for Git, or guarantee that an arbitrary Python program or scientific conclusion is correct.

## 0.1.2 — version consistency fix

This patch aligns `runproof_engine.__version__` with the distribution metadata and adds a regression test that compares the package version to `pyproject.toml`.

## 0.1.1 — path resolution fix

This patch resolves relative run roots before artifact creation. Outputs now remain safely inside an absolute artifact directory even when the caller uses `root="runs"`. A regression test covers the original failure mode.

## 0.1.0 — local evidence core

This release contains the first complete local core of RunProof: named run contexts, real file fingerprints, explicit input capture, bounded and redacted summaries, CSV and JSONL metadata, function source fingerprints, environment snapshots, step tracing, output artifacts, assertions, policy authorization, real HTTP request recording, integrity manifests, replay readiness checks, replay comparison hooks, Explainable Diff, CLI inspection, verification, and run comparison.

The core intentionally does not pretend to instrument arbitrary Python automatically or to reproduce arbitrary runtime state without a workflow runner. Cloud publishing, package installation, shell execution, and specialized adapters remain explicit extension points protected by policy.

[Unreleased]: https://github.com/adnanomar77/runproof-engine/compare/v0.4.3...HEAD
[0.4.3]: https://github.com/adnanomar77/runproof-engine/releases/tag/v0.4.3
[0.4.2]: https://github.com/adnanomar77/runproof-engine/releases/tag/v0.4.2
[0.4.1]: https://github.com/adnanomar77/runproof-engine/releases/tag/v0.4.1
[0.4.0]: https://github.com/adnanomar77/runproof-engine/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/adnanomar77/runproof-engine/releases/tag/v0.3.0
[0.2.0]: https://github.com/adnanomar77/runproof-engine/releases/tag/v0.2.0
