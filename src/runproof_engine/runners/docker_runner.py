"""Docker runner: replay a workflow inside an isolated container."""

from __future__ import annotations

import subprocess  # nosec B404 - required to invoke the docker CLI
from pathlib import Path


class DockerRunner:
    def __init__(self, image: str = "python:3.12-slim", timeout: int = 600):
        self.image = image
        self.timeout = timeout

    def replay(
        self,
        artifact_dir: str | Path,
        command: list[str],
        *,
        allow_network: bool = False,
    ) -> subprocess.CompletedProcess[str]:
        artifact_dir = Path(artifact_dir).resolve()
        if not artifact_dir.exists():
            raise FileNotFoundError(f"Artifact dir not found: {artifact_dir}")

        cmd = [
            "docker", "run", "--rm",
            "-v", f"{artifact_dir}:/runproof:ro",
        ]
        if not allow_network:
            cmd += ["--network", "none"]
        cmd += [self.image, *command]

        # list-form argv without shell=True; no untrusted shell interpolation
        return subprocess.run(  # nosec B603
            cmd, check=False, capture_output=True, text=True, timeout=self.timeout
        )

