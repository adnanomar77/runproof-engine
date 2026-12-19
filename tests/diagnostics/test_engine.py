from runproof_engine.diagnostics.engine import diagnose_manifests


def _step(name, fingerprint="aaa", code="sha1"):
    return {
        "name": name,
        "inputs": [{"type": "builtins.list", "fingerprint": fingerprint}],
        "function": {"module": "__main__", "qualname": name, "source_sha256": code},
    }


def test_identical_manifests_return_none():
    m = {"steps": [_step("s1")]}
    assert diagnose_manifests(m, m) is None


def test_input_change_is_classified():
    left = {"steps": [_step("s1", fingerprint="aaa")]}
    right = {"steps": [_step("s1", fingerprint="bbb")]}
    result = diagnose_manifests(left, right)
    assert result is not None
    assert result.category == "input"
    assert result.step_name == "s1"


def test_code_change_is_classified():
    left = {"steps": [_step("s1", code="sha1")]}
    right = {"steps": [_step("s1", code="sha2")]}
    result = diagnose_manifests(left, right)
    assert result is not None
    assert result.category == "code"
