"""Tests for CertificateGenerator's Ed25519 signing of exported certificates."""
import json

import pytest

from app.core.audit.certificate import CertificateGenerator
from app.core.audit.ledger import AuditLedger
from app.core.audit.signing import CertificateSigner

cryptography = pytest.importorskip("cryptography")

_TEST_KEY = b"test-only-fixed-key-not-for-production"


@pytest.fixture()
def signer(monkeypatch):
    monkeypatch.setattr(
        "app.core.audit.signing.get_or_create_secret",
        lambda key_name, nbytes=32: b"\x09" * 32,
    )
    monkeypatch.setattr("app.core.audit.signing.used_keystore", lambda: True)
    return CertificateSigner()


def test_generated_certificate_is_signed_and_verifiable(tmp_path, signer):
    ledger = AuditLedger(tmp_path / "audit.sqlite3", hmac_key=_TEST_KEY)
    erase_entry = ledger.append_entry("drive_erase", "diskA", {"standard": "nist_800_88_clear", "result": "success"})
    ledger.append_entry(
        "post_erase_verification",
        "diskA",
        {
            "candidates_found": 0,
            "engines_used": ["test_engine"],
            "erase_entry_id": erase_entry.entry_id,
        }
    )
    ledger.close()

    ledger = AuditLedger(tmp_path / "audit.sqlite3", hmac_key=_TEST_KEY)
    out_path = tmp_path / "cert.json"
    generator = CertificateGenerator(ledger, "Operator One", "Test Lab", signer=signer)
    cert = generator.generate_json_certificate("diskA", "Clear - overwrite verified", out_path)

    assert cert["signature_ed25519"] is not None
    assert cert["public_key_ed25519"] is not None
    assert CertificateSigner.verify(
        cert["public_key_ed25519"], cert["integrity_digest"].encode("ascii"), cert["signature_ed25519"]
    )

    on_disk = json.loads(out_path.read_text())
    assert on_disk == cert
    
    trail = cert["certificate"]["audit_trail"]
    assert len(trail) == 2
    assert trail[1]["action"] == "post_erase_verification"
    assert trail[1]["candidates_found"] == 0
    assert trail[1]["engines_used"] == ["test_engine"]
    assert trail[1]["erase_entry_id"] == 1  # 1 because it is the first entry in this test database
    assert isinstance(trail[1]["erase_entry_id"], int)

    limitations = " ".join(cert["certificate"]["limitations"])
    assert "not a digital signature" not in limitations
    assert "Ed25519" in limitations


def test_tampered_certificate_fails_signature_verification(tmp_path, signer):
    ledger = AuditLedger(tmp_path / "audit.sqlite3", hmac_key=_TEST_KEY)
    ledger.append_entry("drive_erase", "diskA", {"standard": "nist_800_88_clear", "result": "success"})
    out_path = tmp_path / "cert.json"
    generator = CertificateGenerator(ledger, "Operator One", "Test Lab", signer=signer)
    cert = generator.generate_json_certificate("diskA", "Clear - overwrite verified", out_path)
    ledger.close()

    tampered_digest = "0" * len(cert["integrity_digest"])
    assert not CertificateSigner.verify(
        cert["public_key_ed25519"], tampered_digest.encode("ascii"), cert["signature_ed25519"]
    )


def test_certificate_embeds_checkpoint_and_standalone_verifier_roundtrip(tmp_path, signer):
    from app.core.audit.checkpoint import InMemoryCheckpointStore
    from scripts.tools.verify_certificate import verify_certificate_file

    store = InMemoryCheckpointStore()
    ledger = AuditLedger(tmp_path / "audit.sqlite3", hmac_key=_TEST_KEY, signer=signer, checkpoints=store)
    ledger.append_entry("drive_erase", "diskA", {"standard": "nist_800_88_clear", "result": "PASS"})
    out_path = tmp_path / "cert.json"
    generator = CertificateGenerator(ledger, "Operator One", "Test Lab", signer=signer)
    cert = generator.generate_json_certificate("diskA", "Clear - overwrite verified", out_path)
    ledger.close()

    cp = cert["certificate"]["ledger_checkpoint"]
    assert cp is not None
    assert cp["entry_count"] == 1
    assert cert["certificate"]["audit_chain_verified_at_issue"]["completeness_verified"] is True

    ok, messages = verify_certificate_file(out_path)
    assert ok, messages

    # Tamper one byte in audit_trail -> standalone verifier must fail
    tampered_path = tmp_path / "tampered.json"
    tampered = json.loads(out_path.read_text())
    tampered["certificate"]["audit_trail"][0]["result"] = "FAIL"
    tampered_path.write_text(json.dumps(tampered))
    ok_bad, _ = verify_certificate_file(tampered_path)
    assert not ok_bad


def test_certificate_limitations_reflect_firmware_purge_status(tmp_path, signer):
    # 1. Without firmware_sanitize -> explicitly states no Purge was executed
    led1 = AuditLedger(tmp_path / "a1.sqlite3", hmac_key=_TEST_KEY)
    led1.append_entry("drive_erase", "diskA", {"standard": "nist_800_88_clear", "result": "PASS"})
    c1 = CertificateGenerator(led1, "Op", "Org", signer=signer).generate_json_certificate(
        "diskA", "Clear", tmp_path / "c1.json"
    )
    led1.close()
    lim1 = " ".join(c1["certificate"]["limitations"])
    assert "No Purge-level or firmware sanitize command" in lim1

    # 2. With firmware_sanitize PASS -> reports purge completion instead of denying it
    led2 = AuditLedger(tmp_path / "a2.sqlite3", hmac_key=_TEST_KEY)
    led2.append_entry(
        "firmware_sanitize",
        "diskB",
        {"method": "nvme_sanitize", "result": "PASS"},
    )
    c2 = CertificateGenerator(led2, "Op", "Org", signer=signer).generate_json_certificate(
        "diskB", "Purge", tmp_path / "c2.json"
    )
    led2.close()
    lim2 = " ".join(c2["certificate"]["limitations"])
    assert "No Purge-level or firmware sanitize command" not in lim2
    assert "nvme_sanitize" in lim2
    assert "reported completion" in lim2


def test_certificate_limitations_flag_incomplete_verification(tmp_path, signer):
    led = AuditLedger(tmp_path / "a_inc.sqlite3", hmac_key=_TEST_KEY)
    erase_entry = led.append_entry("drive_erase", "diskC", {"standard": "single_pass_random", "result": "PASS"})
    led.append_entry(
        "post_erase_verification",
        "diskC",
        {
            "erase_entry_id": erase_entry.entry_id,
            "verdict": "incomplete",
            "check_performed": True,
            "candidates_found": 0,
            "engines_used": ["pytsk3", "png_gap_carver"],
            "engines_crashed": ["photorec"],
            "engine_runs": [
                {"name": "pytsk3", "status": "ran", "candidates_found": 0, "error": None},
                {"name": "photorec", "status": "crashed", "candidates_found": 0, "error": "timeout"},
                {"name": "png_gap_carver", "status": "ran", "candidates_found": 0, "error": None},
            ],
        },
    )
    cert = CertificateGenerator(led, "Op", "Org", signer=signer).generate_json_certificate(
        "diskC", "Clear", tmp_path / "c_inc.json"
    )
    led.close()

    trail_pev = cert["certificate"]["audit_trail"][1]
    assert trail_pev["verdict"] == "incomplete"
    assert trail_pev["engines_crashed"] == ["photorec"]
    limitations = " ".join(cert["certificate"]["limitations"])
    assert "incomplete" in limitations.lower()
    assert "photorec" in limitations


def test_certificate_limitations_flag_incomplete_unavailable_engine(tmp_path, signer):
    led = AuditLedger(tmp_path / "a_unavail.sqlite3", hmac_key=_TEST_KEY)
    erase_entry = led.append_entry("drive_erase", "diskD", {"standard": "single_pass_random", "result": "PASS"})
    led.append_entry(
        "post_erase_verification",
        "diskD",
        {
            "erase_entry_id": erase_entry.entry_id,
            "verdict": "incomplete",
            "check_performed": True,
            "candidates_found": 0,
            "engines_used": ["pytsk3", "png_gap_carver"],
            "engines_unavailable": ["photorec"],
            "engine_runs": [
                {"name": "pytsk3", "status": "ran", "candidates_found": 0, "error": None},
                {"name": "photorec", "status": "unavailable", "candidates_found": 0, "error": None},
                {"name": "png_gap_carver", "status": "ran", "candidates_found": 0, "error": None},
            ],
        },
    )
    cert = CertificateGenerator(led, "Op", "Org", signer=signer).generate_json_certificate(
        "diskD", "Clear", tmp_path / "c_unavail.json"
    )
    led.close()

    trail_pev = cert["certificate"]["audit_trail"][1]
    assert trail_pev["verdict"] == "incomplete"
    assert trail_pev["engines_unavailable"] == ["photorec"]
    limitations = " ".join(cert["certificate"]["limitations"])
    assert "incomplete" in limitations.lower()
    assert "photorec not installed" in limitations
