"""CLI: python -m runproof_engine.diagnostics LEFT_DIR RIGHT_DIR"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .engine import diagnose_manifests


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="runproof-diagnose")
    parser.add_argument("left")
    parser.add_argument("right")
    args = parser.parse_args(argv)

    left = json.loads((Path(args.left) / "manifest.json").read_text(encoding="utf-8"))
    right = json.loads((Path(args.right) / "manifest.json").read_text(encoding="utf-8"))

    result = diagnose_manifests(left, right)
    if result is None:
        print("No diagnostic difference found.")
        return 0
    print(json.dumps({
        "step": result.step_name,
        "category": result.category,
        "suggestion": result.suggestion,
        "evidence": result.evidence,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
