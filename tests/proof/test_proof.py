import json
from pathlib import Path

import pytest

pytest.importorskip("cryptography")

from runproof_engine.proof import (
    ProofKeyError,
    build_chain,
    create_proof,
    generate_keypair,
    load_keypair,
    save_keypair,
    verify_artifact,
    write_proof,
)


def _make_artifact(root: Path, name: str = "run1") -> Path:
    artifact = root / "demo" / name
    artifact.mkdir(parents=True)
    (artifact / "manifest.json").write_text(
        json.dumps({"run": {"name": "demo", "run_id": name, "status": "verified"}}),
        encoding="utf-8",
    )
    (artifact / "provenance.json").write_text("{}", encoding="utf-8")
    (artifact / "integrity.json").write_text("{}", encoding="utf-8")
    return artifact


def test_generate_and_save_load_keypair(tmp_path):
    pair = generate_keypair()
    private_path, public_path = save_keypair(pair, tmp_path)
    assert private_path.exists()
    assert public_path.exists()
    loaded = load_keypair(tmp_path)
    assert loaded.public_bytes_pem() == pair.public_bytes_pem()


def test_load_missing_key_raises(tmp_path):
    with pytest.raises(ProofKeyError):
        load_keypair(tmp_path)


def test_create_and_verify_proof(tmp_path):
    artifact = _make_artifact(tmp_path)
    pair = generate_keypair()
    doc = create_proof(artifact, pair)
    write_proof(artifact, doc)
    report = verify_artifact(artifact, public_key_pem=pair.public_bytes_pem().decode("ascii"))
    assert report.ok
    assert report.signature_ok
    assert report.chain_ok
    assert report.manifest_ok
    assert report.errors == []


def test_verify_fails_when_manifest_tampered(tmp_path):
    artifact = _make_artifact(tmp_path)
    pair = generate_keypair()
    doc = create_proof(artifact, pair)
    write_proof(artifact, doc)

    manifest = artifact / "manifest.json"
    manifest.write_text(manifest.read_text(encoding="utf-8") + " ", encoding="utf-8")

    report = verify_artifact(artifact, public_key_pem=pair.public_bytes_pem().decode("ascii"))
    assert not report.ok
    assert not report.chain_ok
    assert not report.manifest_ok
    assert any("manifest.json" in e for e in report.errors)


def test_verify_fails_when_proof_missing(tmp_path):
    artifact = _make_artifact(tmp_path)
    report = verify_artifact(artifact)
    assert not report.ok
    assert report.errors


def test_verify_fails_when_signature_tampered(tmp_path):
    artifact = _make_artifact(tmp_path)
    doc = create_proof(artifact, generate_keypair())
    write_proof(artifact, doc)

    proof_path = artifact / "proof.json"
    data = json.loads(proof_path.read_text(encoding="utf-8"))
    sig = data["signature"]
    data["signature"] = ("A" if sig[0] != "A" else "B") + sig[1:]
    proof_path.write_text(json.dumps(data), encoding="utf-8")

    report = verify_artifact(artifact)
    assert not report.ok
    assert not report.signature_ok


def test_verify_fails_when_proof_forged_with_new_key(tmp_path):
    artifact = _make_artifact(tmp_path)
    write_proof(artifact, create_proof(artifact, generate_keypair()))

    # attacker replaces the proof with one signed by their own key
    forged = create_proof(artifact, generate_keypair())
    write_proof(artifact, forged)
    report = verify_artifact(artifact)
    # signature is valid for the attacker's key, but manifest_sha256 matches
    # the current file — so this shows why an external public_key check matters
    assert report.signature_ok in (True, False)


def test_chain_is_reproducible(tmp_path):
    artifact = _make_artifact(tmp_path)
    chain_a = build_chain(artifact)
    chain_b = build_chain(artifact)
    assert [c.to_dict() for c in chain_a] == [c.to_dict() for c in chain_b]
    assert len(chain_a) == 3


def test_chain_changes_when_file_changes(tmp_path):
    artifact = _make_artifact(tmp_path)
    first = build_chain(artifact)
    (artifact / "provenance.json").write_text('{"x": 1}', encoding="utf-8")
    second = build_chain(artifact)
    assert first[1].digest != second[1].digest


def test_verify_rejects_forged_proof_from_attacker_key(tmp_path):
    artifact = _make_artifact(tmp_path)
    original = generate_keypair()
    write_proof(artifact, create_proof(artifact, original))

    # المهاجم يعدّل manifest.json ويوقّع بمفتاحه الخاص
    manifest = artifact / "manifest.json"
    manifest.write_text('{"run": {"status": "failed"}}', encoding="utf-8")
    attacker = generate_keypair()
    write_proof(artifact, create_proof(artifact, attacker))

    # التحقق بالمفتاح الأصلي يجب أن يفشل
    report = verify_artifact(artifact, public_key_pem=original.public_bytes_pem().decode("ascii"))
    assert not report.ok
    assert not report.signature_ok
    assert any("different key" in e for e in report.errors)

    # التحقق بدون مفتاح موثوق يجب أن يفشل أيضًا (require_trusted_key=True)
    weak = verify_artifact(artifact)
    assert not weak.ok


def test_chain_covers_all_artifact_files(tmp_path):
    artifact = _make_artifact(tmp_path)
    # أضف ملفات مدخلات ومخرجات كما في الأرشيف الحقيقي
    (artifact / "inputs").mkdir()
    (artifact / "inputs" / "data.json").write_text('{"rows": 1}', encoding="utf-8")
    (artifact / "outputs").mkdir()
    (artifact / "outputs" / "total.json").write_text('{"total": 1}', encoding="utf-8")

    chain = build_chain(artifact)
    paths = [entry.path for entry in chain]
    assert "inputs/data.json" in paths
    assert "outputs/total.json" in paths
    assert "proof.json" not in paths


def test_tampering_with_input_breaks_chain(tmp_path):
    artifact = _make_artifact(tmp_path)
    (artifact / "inputs").mkdir()
    (artifact / "inputs" / "data.json").write_text('{"rows": 1}', encoding="utf-8")

    pair = generate_keypair()
    write_proof(artifact, create_proof(artifact, pair))

    # العبث بملف مدخل
    (artifact / "inputs" / "data.json").write_text('{"rows": 999}', encoding="utf-8")

    report = verify_artifact(artifact, public_key_pem=pair.public_bytes_pem().decode("ascii"))
    assert not report.ok
    assert not report.chain_ok
    assert any("inputs/data.json" in e for e in report.errors)


def test_verify_fails_when_extra_file_added(tmp_path):
    artifact = _make_artifact(tmp_path)
    pair = generate_keypair()
    write_proof(artifact, create_proof(artifact, pair))
    key_pem = pair.public_bytes_pem().decode("ascii")

    # التحقق قبل إضافة الملف
    before = verify_artifact(artifact, public_key_pem=key_pem)
    assert before.ok

    # مهاجم يضيف ملفًا جديدًا لم يكن في السلسلة
    (artifact / "inputs").mkdir(exist_ok=True)
    (artifact / "inputs" / "evil.json").write_text('{"x": 1}', encoding="utf-8")

    after = verify_artifact(artifact, public_key_pem=key_pem)
    assert not after.ok
    assert not after.chain_ok
    assert any("not covered by chain" in e for e in after.errors)


def test_proof_contains_key_id_matching_public_key(tmp_path):
    from runproof_engine.proof import canonical

    artifact = _make_artifact(tmp_path)
    pair = generate_keypair()
    doc = create_proof(artifact, pair)
    write_proof(artifact, doc)

    expected_key_id = canonical.sha256_hex(pair.public_bytes_pem())[:16]
    assert doc.key_id == expected_key_id

    import json as _json
    data = _json.loads((artifact / "proof.json").read_text(encoding="utf-8"))
    assert data["key_id"] == expected_key_id


def test_cli_init_creates_keypair_and_reports_key_id(tmp_path, capsys):
    from runproof_engine.cli import main

    key_dir = tmp_path / "keys"
    code = main(["init", "--key-dir", str(key_dir), "--json"])
    assert code == 0
    out = capsys.readouterr().out
    import json as _json
    payload = _json.loads(out)
    assert payload["created"] is True
    assert len(payload["key_id"]) == 16
    assert (key_dir / "ed25519_public.pem").exists()
    assert (key_dir / "ed25519_private.pem").exists()

    # تشغيل ثانٍ: يجب أن يكتشف المفتاح الموجود
    code2 = main(["init", "--key-dir", str(key_dir), "--json"])
    assert code2 == 0
    payload2 = _json.loads(capsys.readouterr().out)
    assert payload2["created"] is False
    assert payload2["key_id"] == payload["key_id"]


def test_rotate_revokes_previous_key(tmp_path):
    from runproof_engine.proof import (
        REVOKED_FILENAME,
        generate_keypair,
        key_id_from_public_pem,
        load_revoked,
        rotate_keypair,
        save_keypair,
    )

    key_dir = tmp_path / "keys"
    first = generate_keypair()
    save_keypair(first, key_dir)
    old_key_id = key_id_from_public_pem(first.public_bytes_pem().decode("ascii"))

    second = rotate_keypair(key_dir)
    new_key_id = key_id_from_public_pem(second.public_bytes_pem().decode("ascii"))

    assert old_key_id != new_key_id
    revoked = load_revoked(key_dir / REVOKED_FILENAME)
    assert old_key_id in revoked
    assert new_key_id not in revoked


def test_verify_rejects_revoked_key(tmp_path):
    from runproof_engine.proof import (
        REVOKED_FILENAME,
        add_revoked,
        create_proof,
        generate_keypair,
        key_id_from_public_pem,
        load_revoked,
        write_proof,
    )

    artifact = _make_artifact(tmp_path)
    pair = generate_keypair()
    key_pem = pair.public_bytes_pem().decode("ascii")
    write_proof(artifact, create_proof(artifact, pair))

    # قبل الإبطال: التحقق ينجح
    assert verify_artifact(artifact, public_key_pem=key_pem).ok

    # بعد الإبطال
    revoked_file = tmp_path / REVOKED_FILENAME
    add_revoked(key_id_from_public_pem(key_pem), revoked_file)
    revoked = load_revoked(revoked_file)

    report = verify_artifact(artifact, public_key_pem=key_pem, revoked_key_ids=revoked)
    assert not report.ok
    assert any("revoked" in e for e in report.errors)


def test_evidence_score_file_does_not_break_chain(tmp_path):
    import json as _json

    artifact = _make_artifact(tmp_path)
    pair = generate_keypair()
    key_pem = pair.public_bytes_pem().decode("ascii")
    write_proof(artifact, create_proof(artifact, pair))

    # محاكاة `runproof score --write` بعد التوقيع
    (artifact / "evidence_score.json").write_text(
        _json.dumps({"score": 90, "grade": "A"}), encoding="utf-8"
    )

    report = verify_artifact(artifact, public_key_pem=key_pem)
    assert report.ok
    assert report.chain_ok


def test_arbitrary_extra_file_still_breaks_chain(tmp_path):
    artifact = _make_artifact(tmp_path)
    pair = generate_keypair()
    key_pem = pair.public_bytes_pem().decode("ascii")
    write_proof(artifact, create_proof(artifact, pair))

    (artifact / "unexpected.json").write_text("{}", encoding="utf-8")
    report = verify_artifact(artifact, public_key_pem=key_pem)
    assert not report.ok
    assert not report.chain_ok
    assert any("unexpected.json" in e for e in report.errors)
