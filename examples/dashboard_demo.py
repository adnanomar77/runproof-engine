"""Launch the local dashboard over the run archive.

Run:
    python examples/dashboard_demo.py [runs_dir]
"""

from __future__ import annotations

import sys
import threading
import webbrowser
from pathlib import Path

import uvicorn

from runproof_engine.dashboard.app import create_app


def main() -> int:
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("runs")
    if not root.exists():
        print(f"runs directory not found: {root}")
        return 2

    app = create_app(root.expanduser().resolve())
    host, port = "127.0.0.1", 8765
    url = f"http://{host}:{port}/"
    print(f"RunProof dashboard: {url}")
    print("Press Ctrl+C to stop.")
    threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    uvicorn.run(app, host=host, port=port, log_level="warning")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
