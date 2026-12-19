from .docker_runner import DockerRunner


def get_runner(name: str):
    if name == "docker":
        return DockerRunner
    raise ValueError(f"Unknown runner: {name!r}")


__all__ = ["DockerRunner", "get_runner"]
