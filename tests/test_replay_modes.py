from runproof_engine.replay_modes import ReplayMode, drift_report


def test_identical_outputs():
    r = drift_report({"a": 1, "b": "x"}, {"a": 1, "b": "x"})
    assert r["identical"] is True
    assert r["fields"] == []


def test_numeric_drift_within_tolerance():
    r = drift_report({"x": 1.0}, {"x": 1.0 + 5e-7}, tolerance=1e-6)
    assert r["identical"] is True


def test_numeric_drift_exceeds_tolerance():
    r = drift_report({"x": 1.0}, {"x": 1.001}, tolerance=1e-6)
    assert r["identical"] is False
    assert r["fields"][0]["drift"] > 1e-6


def test_string_difference():
    r = drift_report({"label": "a"}, {"label": "b"})
    assert r["identical"] is False
    assert r["fields"][0]["field"] == "label"


def test_enum_values():
    assert ReplayMode.STRICT.value == "strict"
    assert ReplayMode.TOLERANT.value == "tolerant"
    assert ReplayMode.STRUCTURAL.value == "structural"
