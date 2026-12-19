import pytest


def test_unknown_runner_raises():
    from runproof_engine.runners import get_runner
    with pytest.raises(ValueError):
        get_runner("nope")


def test_docker_runner_missing_dir(tmp_path):
    from runproof_engine.runners.docker_runner import DockerRunner
    with pytest.raises(FileNotFoundError):
        DockerRunner().replay(tmp_path / "missing", ["echo", "hi"])


def test_docker_runner_builds_isolated_command(tmp_path, monkeypatch):
    from runproof_engine.runners import docker_runner
    run_dir = tmp_path / "run"
    run_dir.mkdir()

    captured = {}

    def fake_run(cmd, **kwargs):
        captured["cmd"] = cmd
        return type("R", (), {"stdout": "ok", "stderr": "", "returncode": 0})()

    monkeypatch.setattr(docker_runner.subprocess, "run", fake_run)
    docker_runner.DockerRunner().replay(run_dir, ["python", "-c", "print(1)"])

    assert "--network" in captured["cmd"]
    assert captured["cmd"][captured["cmd"].index("--network") + 1] == "none"
    assert any(":/runproof:ro" in part for part in captured["cmd"])
