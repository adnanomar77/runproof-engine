"""CLI: python -m runproof_engine.runners ARTIFACT_DIR -- COMMAND..."""

from __future__ import annotations

import argparse
import sys

from .docker_runner import DockerRunner


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="runproof-runner")
    parser.add_argument("artifact_dir")
    parser.add_argument("--image", default="python:3.12-slim")
    parser.add_argument("--allow-network", action="store_true")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)

    command = args.command
    if command and command[0] == "--":
        command = command[1:]
    if not command:
        parser.error("Provide a command after --")

    result = DockerRunner(image=args.image).replay(
        args.artifact_dir, command, allow_network=args.allow_network,
    )
    print(result.stdout)
    if result.stderr:
        print(result.stderr, file=sys.stderr)
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
