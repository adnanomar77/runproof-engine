from __future__ import annotations

import argparse
import json
import runpy
import sys
from pathlib import Path
from typing import Any

from .auto import auto_run
from .replay import LoadedRun, load_run


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="runproof", description="Inspect and compare RunProof artifacts")
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser("run", help="run a Python script with automatic observation")
    run_parser.add_argument("script", type=Path)
    run_parser.add_argument("script_args", nargs="*")
    run_parser.add_argument("--root", type=Path, default=Path("runs"))
    run_parser.add_argument("--backend", choices=("auto", "monitoring", "trace"), default="auto")
    run_parser.add_argument("--no-audit", action="store_true", help="disable runtime audit events")
    run_parser.add_argument("--capture-output", action="append", default=[], help="capture a file written by the script")

    replay_parser = subparsers.add_parser("replay", help="re-run a Python script and compare it with an artifact")
    replay_parser.add_argument("artifact", type=Path)
    replay_parser.add_argument("script", type=Path)
    replay_parser.add_argument("script_args", nargs="*")
    replay_parser.add_argument("--root", type=Path, default=Path("runs"))
    replay_parser.add_argument("--backend", choices=("auto", "monitoring", "trace"), default="auto")
    replay_parser.add_argument("--no-audit", action="store_true", help="disable runtime audit events")
    replay_parser.add_argument("--capture-output", action="append", default=[], help="capture a file written by the script")
    replay_parser.add_argument("--mode", choices=("strict", "fresh"), default="strict")

    inspect_parser = subparsers.add_parser("inspect", help="inspect a run artifact")
    inspect_parser.add_argument("path", type=Path)
    inspect_parser.add_argument("--json", action="store_true", dest="as_json")

    verify_parser = subparsers.add_parser("verify", help="verify input and output integrity")
    verify_parser.add_argument("path", type=Path)
    verify_parser.add_argument("--json", action="store_true", dest="as_json")

    diff_parser = subparsers.add_parser("diff", help="compare two run artifacts")
    diff_parser.add_argument("left", type=Path)
    diff_parser.add_argument("right", type=Path)
    diff_parser.add_argument("--json", action="store_true", dest="as_json")

    diagnose_parser = subparsers.add_parser("diagnose", help="causally diagnose differences between two run artifacts")
    diagnose_parser.add_argument("left", type=Path)
    diagnose_parser.add_argument("right", type=Path)
    diagnose_parser.add_argument("--json", action="store_true", dest="as_json")

    export_parser = subparsers.add_parser("export-mlflow", help="export a run artifact to MLflow")
    export_parser.add_argument("artifact", type=Path)
    export_parser.add_argument("--experiment", default="runproof")
    export_parser.add_argument("--tracking-uri", default=None)

    replay_docker = subparsers.add_parser("replay-docker", help="replay a workflow inside an isolated Docker container")
    replay_docker.add_argument("artifact", type=Path)
    replay_docker.add_argument("--image", default="python:3.12-slim")
    replay_docker.add_argument("--allow-network", action="store_true")
    replay_docker.add_argument("docker_command", nargs=argparse.REMAINDER)

    dashboard_parser = subparsers.add_parser("dashboard", help="launch the local read-only dashboard")
    dashboard_parser.add_argument("--root", type=Path, default=Path("runs"))
    dashboard_parser.add_argument("--host", default="127.0.0.1")
    dashboard_parser.add_argument("--port", type=int, default=8765)
    dashboard_parser.add_argument("--no-browser", action="store_true")
    dashboard_parser.add_argument("--allow-non-local", action="store_true", help="allow binding to a non-loopback host (no authentication)")

    sign_parser = subparsers.add_parser("sign", help="sign a run artifact with an Ed25519 proof")
    sign_parser.add_argument("artifact", type=Path)
    sign_parser.add_argument("--key-dir", type=Path, default=None)

    verify_proof_parser = subparsers.add_parser("verify-proof", help="verify a signed proof")
    verify_proof_parser.add_argument("artifact", type=Path)
    verify_proof_parser.add_argument("--public-key", type=Path, default=None, help="path to a trusted Ed25519 public key PEM")
    verify_proof_parser.add_argument("--revoked", type=Path, default=None, help="path to a revoked.json list of key ids")
    verify_proof_parser.add_argument("--allow-untrusted", action="store_true", help="verify internal consistency only (no authenticity check)")
    verify_proof_parser.add_argument("--json", action="store_true", dest="as_json")

    score_parser = subparsers.add_parser("score", help="compute an Evidence Completeness Score")
    score_parser.add_argument("artifact", type=Path)
    score_parser.add_argument("--public-key", type=Path, default=None, help="trusted Ed25519 public key PEM for the proof bonus")
    score_parser.add_argument("--json", action="store_true", dest="as_json")
    score_parser.add_argument("--write", action="store_true", help="save the score as evidence_score.json")

    init_parser = subparsers.add_parser("init", help="create the signing key pair (or show the existing one)")
    init_parser.add_argument("--key-dir", type=Path, default=None)
    init_parser.add_argument("--force", action="store_true", help="replace an existing key pair")
    init_parser.add_argument("--json", action="store_true", dest="as_json")

    rotate_parser = subparsers.add_parser("rotate", help="generate a new signing key pair and revoke the old one")
    rotate_parser.add_argument("--key-dir", type=Path, default=None)
    rotate_parser.add_argument("--json", action="store_true", dest="as_json")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "run":
            return _run_script(args)
        if args.command == "replay":
            return _replay_script(args)
        if args.command == "diagnose":
            return _diagnose(args)
        if args.command == "export-mlflow":
            return _export_mlflow(args)
        if args.command == "replay-docker":
            return _replay_docker(args)
        if args.command == "dashboard":
            return _dashboard(args)
        if args.command == "sign":
            return _sign(args)
        if args.command == "verify-proof":
            return _verify_proof(args)
        if args.command == "score":
            return _score(args)
        if args.command == "init":
            return _init(args)
        if args.command == "rotate":
            return _rotate(args)
        if args.command == "inspect":
            run = load_run(args.path)
            payload = run.manifest
            text = json.dumps(payload, indent=2, ensure_ascii=False) if args.as_json else _inspect_text(run)
        elif args.command == "verify":
            run = load_run(args.path)
            report = run.verify_integrity()
            payload = report.to_dict()
            text = json.dumps(payload, indent=2, ensure_ascii=False) if args.as_json else str(report)
            print(text)
            return 0 if report.status == "verified" else 2
        else:
            left = load_run(args.left)
            right = load_run(args.right)
            comparison = left.diff(right)
            payload = comparison.to_dict()
            text = json.dumps(payload, indent=2, ensure_ascii=False) if args.as_json else comparison.render()
        print(text)
        return 0
    except (OSError, ValueError, KeyError) as error:
        print(f"runproof: {error}", file=sys.stderr)
        return 2


def _diagnose(args: argparse.Namespace) -> int:
    from .diagnostics.engine import diagnose_manifests

    left = load_run(args.left)
    right = load_run(args.right)
    result = diagnose_manifests(left.manifest, right.manifest)
    if result is None:
        print("No diagnostic difference found.")
        return 0
    if args.as_json:
        print(json.dumps(result.to_dict(), indent=2, ensure_ascii=False))
    else:
        print(f"step: {result.step_name}")
        print(f"category: {result.category}")
        print(f"suggestion: {result.suggestion}")
        if len(result.causes) > 1:
            print("causes:")
            for cause in result.causes:
                print(f"  {cause.rank}. {cause.step_name} ({cause.category})")
        if result.downstream:
            print(f"downstream: {', '.join(result.downstream)}")
    return 0


def _export_mlflow(args: argparse.Namespace) -> int:
    from .exporters.mlflow_export import export_to_mlflow

    run_id = export_to_mlflow(
        args.artifact,
        experiment_name=args.experiment,
        tracking_uri=args.tracking_uri,
    )
    print(f"Logged to MLflow run_id={run_id}")
    return 0


def _replay_docker(args: argparse.Namespace) -> int:
    from .runners import get_runner

    command = list(args.docker_command)
    if command and command[0] == "--":
        command = command[1:]
    if not command:
        print("runproof: replay-docker requires a command after --", file=sys.stderr)
        return 2
    runner = get_runner("docker")(image=args.image)
    result = runner.replay(args.artifact, command, allow_network=args.allow_network)
    if result.stdout:
        print(result.stdout)
    if result.stderr:
        print(result.stderr, file=sys.stderr)
    return result.returncode


def _rotate(args: argparse.Namespace) -> int:
    from .proof import (
        REVOKED_FILENAME,
        default_key_dir,
        key_id_from_public_pem,
        load_revoked,
        rotate_keypair,
    )

    key_dir = (args.key_dir or default_key_dir()).expanduser()
    pair = rotate_keypair(key_dir)
    new_key_id = key_id_from_public_pem(pair.public_bytes_pem().decode("ascii"))
    revoked = sorted(load_revoked(key_dir / REVOKED_FILENAME))
    if args.as_json:
        print(json.dumps({
            "key_dir": str(key_dir),
            "new_key_id": new_key_id,
            "revoked": revoked,
        }, indent=2, ensure_ascii=False))
    else:
        print(f"new key_id: {new_key_id}")
        print(f"key_dir: {key_dir}")
        if revoked:
            print(f"revoked: {', '.join(revoked)}")
    return 0


def _init(args: argparse.Namespace) -> int:
    from .proof import (
        canonical,
        default_key_dir,
        ensure_keypair,
        generate_keypair,
        load_keypair,
        save_keypair,
    )

    key_dir = (args.key_dir or default_key_dir()).expanduser()
    if args.force:
        pair = generate_keypair()
        private_path, public_path = save_keypair(pair, key_dir)
        created = True
    else:
        try:
            pair = load_keypair(key_dir)
            private_path = key_dir / "ed25519_private.pem"
            public_path = key_dir / "ed25519_public.pem"
            created = False
        except Exception:  # noqa: BLE001 - missing or unreadable key: create one
            pair = ensure_keypair(key_dir)
            private_path = key_dir / "ed25519_private.pem"
            public_path = key_dir / "ed25519_public.pem"
            created = True

    public_pem = pair.public_bytes_pem().decode("ascii")
    key_id = canonical.sha256_hex(public_pem.encode("ascii"))[:16]

    if args.as_json:
        print(json.dumps({
            "created": created,
            "key_dir": str(key_dir),
            "key_id": key_id,
            "private_key": str(private_path),
            "public_key": str(public_path),
        }, indent=2, ensure_ascii=False))
    else:
        state = "created" if created else "existing"
        print(f"key pair: {state}")
        print(f"key_dir: {key_dir}")
        print(f"key_id: {key_id}")
        print(f"public_key: {public_path}")
        print("Keep the private key secret; share only the public key with verifiers.")
    return 0


def _score(args: argparse.Namespace) -> int:
    from .proof import compute_score, write_score

    artifact = args.artifact.expanduser().resolve()
    public_key_pem = args.public_key.read_text(encoding="utf-8") if args.public_key else None
    result = compute_score(artifact, public_key_pem=public_key_pem)
    if args.write:
        write_score(artifact, result)
    if args.as_json:
        print(json.dumps(result.to_dict(), indent=2, ensure_ascii=False))
    else:
        print(f"score: {result.score}/100 (grade {result.grade})")
        for finding in result.findings:
            mark = "ok" if finding.passed else "missing"
            print(f"  [{mark}] {finding.code}: {finding.points}/{finding.max_points} — {finding.description}")
    return 0


def _sign(args: argparse.Namespace) -> int:
    from .proof import create_proof, ensure_keypair, write_proof

    artifact = args.artifact.expanduser().resolve()
    if not artifact.is_dir():
        print(f"runproof: not a directory: {artifact}", file=sys.stderr)
        return 2
    try:
        keypair = ensure_keypair(args.key_dir)
        document = create_proof(artifact, keypair)
        path = write_proof(artifact, document)
    except Exception as error:  # noqa: BLE001 - surface any proof error to the CLI
        print(f"runproof: sign failed: {error}", file=sys.stderr)
        return 2
    print(f"signed: {path}")
    print(f"chain_root: {document.chain_root}")
    print(f"manifest_sha256: {document.manifest_sha256}")
    return 0


def _verify_proof(args: argparse.Namespace) -> int:
    from .proof import verify_artifact

    artifact = args.artifact.expanduser().resolve()
    public_key_pem = args.public_key.read_text(encoding="utf-8") if args.public_key else None
    revoked = None
    if getattr(args, "revoked", None):
        from .proof import load_revoked
        revoked = load_revoked(args.revoked)
    report = verify_artifact(
        artifact,
        public_key_pem=public_key_pem,
        require_trusted_key=not args.allow_untrusted,
        revoked_key_ids=revoked,
    )
    if args.as_json:
        print(json.dumps(report.to_dict(), indent=2, ensure_ascii=False))
    else:
        print(f"ok: {report.ok}")
        print(f"signature: {report.signature_ok}")
        print(f"chain: {report.chain_ok}")
        print(f"manifest: {report.manifest_ok}")
        print(f"checked_files: {report.checked_files}")
        for err in report.errors:
            print(f"error: {err}")
    return 0 if report.ok else 2


def _dashboard(args: argparse.Namespace) -> int:
    import threading
    import webbrowser

    import uvicorn

    from .dashboard.app import create_app

    loopback_hosts = {"127.0.0.1", "localhost", "::1"}
    if args.host not in loopback_hosts:
        print(
            "runproof: warning: the dashboard has no authentication. "
            f"Binding to {args.host!r} exposes it to other machines on the network.",
            file=sys.stderr,
        )
        if not args.allow_non_local:
            print(
                "runproof: refusing to bind to a non-loopback host without --allow-non-local.",
                file=sys.stderr,
            )
            return 2

    app = create_app(args.root.expanduser().resolve())
    url = f"http://{args.host}:{args.port}/"
    if not args.no_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    print(f"RunProof dashboard listening on {url}")
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")
    return 0


def _execute_script(args: argparse.Namespace, *, name: str | None = None) -> tuple[Any, int]:
    script = args.script.expanduser().resolve()
    if not script.is_file():
        raise FileNotFoundError(script)
    old_argv = sys.argv
    sys.argv = [str(script), *args.script_args]
    captured = auto_run(
        name or script.stem,
        root=args.root,
        backend=args.backend,
        include_paths=[script.parent],
        capture_audit=not args.no_audit,
        capture_outputs=args.capture_output,
    )
    exit_code = 0
    try:
        with captured:
            runpy.run_path(str(script), run_name="__main__")
    except SystemExit as error:
        exit_code = int(error.code) if isinstance(error.code, int) else 1
    except BaseException as error:  # noqa: BLE001 - the target script may raise any exception
        print(f"runproof: target failed: {error}", file=sys.stderr)
        exit_code = 1
    finally:
        sys.argv = old_argv
    return captured.context.result, exit_code


def _run_script(args: argparse.Namespace) -> int:
    result, exit_code = _execute_script(args)
    print(f"status: {result.status}")
    print(f"run_id: {result.run_id}")
    print(f"artifact_dir: {result.artifact_dir}")
    return exit_code if exit_code else (0 if result.status == "verified" else 2)


def _replay_script(args: argparse.Namespace) -> int:
    previous = load_run(args.artifact)
    replayed, exit_code = _execute_script(args, name=f"{previous.name}_replay")
    report = previous.replay(mode=args.mode, runner=lambda _previous: replayed.artifact_dir)
    print(f"status: {report.status}")
    print(f"run_id: {report.run_id}")
    print(f"compared_run_id: {report.compared_run_id}")
    print(f"artifact_dir: {replayed.artifact_dir}")
    if exit_code:
        return exit_code
    return 0 if report.status == "verified" else 2


def _inspect_text(run: LoadedRun) -> str:
    manifest = run.manifest
    run_info = manifest.get("run", {})
    return "\n".join([
        f"name: {run_info.get('name')}",
        f"run_id: {run_info.get('run_id')}",
        f"status: {run_info.get('status')}",
        f"inputs: {len(manifest.get('inputs', []))}",
        f"steps: {len(manifest.get('steps', []))}",
        f"outputs: {len(manifest.get('outputs', []))}",
        f"checks: {len(manifest.get('checks', []))}",
    ])

