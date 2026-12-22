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


def _step(name, fingerprint="aaa", code="sha1"):
    return {
        "name": name,
        "inputs": [{"type": "builtins.list", "fingerprint": fingerprint}],
        "function": {"module": "__main__", "qualname": name, "source_sha256": code},
    }


def test_ranked_causes_list_all_divergent_steps():
    from runproof_engine.diagnostics.engine import diagnose_manifests

    left = {"steps": [_step("s1", "a"), _step("s2", "b"), _step("s3", "c")]}
    right = {"steps": [_step("s1", "a"), _step("s2", "X"), _step("s3", "Y")]}
    result = diagnose_manifests(left, right)
    assert result is not None
    assert result.step_name == "s2"
    assert [c.step_name for c in result.causes] == ["s2", "s3"]
    assert [c.rank for c in result.causes] == [0, 1]


def test_downstream_lists_steps_after_primary():
    from runproof_engine.diagnostics.engine import diagnose_manifests

    left = {"steps": [_step("s1", "a"), _step("s2", "b"), _step("s3", "c")]}
    right = {"steps": [_step("s1", "a"), _step("s2", "X"), _step("s3", "c")]}
    result = diagnose_manifests(left, right)
    assert result is not None
    assert result.step_name == "s2"
    assert result.downstream == ["s3"]


def test_diagnosis_result_to_dict():
    from runproof_engine.diagnostics.engine import diagnose_manifests

    left = {"steps": [_step("s1", "a"), _step("s2", "b")]}
    right = {"steps": [_step("s1", "a"), _step("s2", "X")]}
    result = diagnose_manifests(left, right)
    assert result is not None
    payload = result.to_dict()
    assert payload["step_name"] == "s2"
    assert payload["causes"][0]["step_name"] == "s2"
    assert "downstream" in payload
