"""Unit tests for full-ledger PDF/JSON export."""
import json
import sqlite3

import pytest

from app.config.constants import ACTION_REPORT_EXPORT
from app.core.audit.checkpoint import InMemoryCheckpointStore
from app.core.audit.ledger import AuditLedger
from app.core.audit.signing import CertificateSigner
from app.core.reporting.report_builder import build_ledger_report, export_ledger_report

# Fixed test-only key: keeps tests hermetic and never touches the OS keystore.
_TEST_KEY = b"test-only-fixed-key-not-for-production"


def test_intact_ledger_export_builds_pdf_json_and_logs_export(tmp_path):
    ledger = AuditLedger(tmp_path / "audit.sqlite3", hmac_key=_TEST_KEY)
    e1 = ledger.append_entry("drive_erase", "/dev/disk99", {"standard": "nist_800_88_clear", "result": "PASS"})
    e2 = ledger.append_entry("file_erase", "/tmp/secret.txt", {"bytes_overwritten": 4096, "result": "PASS"})

    result = export_ledger_report(ledger, tmp_path / "reports")

    assert result.json_path.is_file()
    assert result.pdf_path.is_file()
    assert result.pdf_path.read_bytes().startswith(b"%PDF")

    data = json.loads(result.json_path.read_text(encoding="utf-8"))
    assert data["report_type"] == "audit_ledger_export"
    assert data["summary"]["chain_status"] == "INTACT"
    assert data["summary"]["chain_verification"]["ok"] is True
    assert data["summary"]["entries_count"] == 2
    assert data["summary"]["checkpoint"]["present"] is False

    rows = data["sections"][0]["rows"]
    assert len(rows) == 2
    assert rows[0]["entry_id"] == e1.entry_id
    assert rows[0]["prev_hash"] == e1.prev_hash
    assert rows[0]["entry_hash"] == e1.entry_hash
    assert "nist_800_88_clear" in rows[0]["payload_summary"]
    assert rows[1]["entry_id"] == e2.entry_id
    assert rows[1]["entry_hash"] == e2.entry_hash

    limitations_text = " ".join(data["summary"]["limitations"]).lower()
    assert "not a pki" in limitations_text
    assert "same-machine" in limitations_text

    # Self-logging: the export appended a report_export entry after snapshotting.
    all_entries = ledger.get_entries()
    assert len(all_entries) == 3
    assert all_entries[-1].action == ACTION_REPORT_EXPORT
    assert all_entries[-1].payload["entries_exported"] == 2
    assert all_entries[-1].payload["chain_ok"] is True
    assert ledger.verify_chain().ok
    ledger.close()


def test_intact_ledger_export_includes_signed_checkpoint_status(tmp_path, monkeypatch):
    pytest.importorskip("cryptography")
    monkeypatch.setattr(
        "app.core.audit.signing.get_or_create_secret",
        lambda key_name, nbytes=32: b"\x07" * 32,
    )
    monkeypatch.setattr("app.core.audit.signing.used_keystore", lambda: True)

    store = InMemoryCheckpointStore()
    signer = CertificateSigner()
    ledger = AuditLedger(tmp_path / "audit.sqlite3", hmac_key=_TEST_KEY, signer=signer, checkpoints=store)
    ledger.append_entry("file_erase", "/tmp/a.txt", {"result": "PASS"})
    head = ledger.append_entry("file_erase", "/tmp/b.txt", {"result": "PASS"})

    report = build_ledger_report(ledger)

    assert report.summary["chain_status"] == "INTACT"
    assert report.summary["completeness_verified"] is True
    assert report.summary["checkpoint"]["present"] is True
    assert report.summary["checkpoint"]["signature_valid"] is True
    assert report.summary["checkpoint"]["entry_count"] == 2
    assert report.summary["checkpoint"]["head_hash"] == head.entry_hash
    assert len(ledger.get_entries()) == 3
    assert ledger.verify_chain().completeness_verified is True
    ledger.close()


def test_tampered_ledger_export_reports_broken_never_intact(tmp_path):
    db_path = tmp_path / "audit.sqlite3"
    ledger = AuditLedger(db_path, hmac_key=_TEST_KEY)
    ledger.append_entry("file_erase", "/tmp/a.txt", {"standard": "single_pass_zero"})
    ledger.append_entry("file_erase", "/tmp/b.txt", {"standard": "single_pass_zero"})
    ledger.close()

    conn = sqlite3.connect(str(db_path))
    conn.execute("DROP TRIGGER IF EXISTS prevent_audit_update")
    conn.execute(
        "UPDATE audit_entries SET payload = ? WHERE entry_id = 1",
        (json.dumps({"standard": "TAMPERED"}),),
    )
    conn.commit()
    conn.close()

    reopened = AuditLedger(db_path, hmac_key=_TEST_KEY)
    result = export_ledger_report(reopened, tmp_path / "reports")

    raw_json = result.json_path.read_text(encoding="utf-8")
    data = json.loads(raw_json)
    assert data["summary"]["chain_status"] == "BROKEN"
    assert data["summary"]["chain_verification"]["ok"] is False
    assert data["summary"]["chain_verification"]["status"] == "broken"
    assert data["summary"]["chain_verification"]["broken_at_entry_id"] == 1
    assert "BROKEN" in data["title"]
    assert "BROKEN" in data["notice"]
    assert "intact" not in raw_json.lower()

    assert reopened.get_entries()[-1].action == ACTION_REPORT_EXPORT
    assert reopened.get_entries()[-1].payload["chain_ok"] is False
    assert not reopened.verify_chain().ok
    reopened.close()


def test_truncated_ledger_export_reports_broken_before_logging_export(tmp_path, monkeypatch):
    pytest.importorskip("cryptography")
    monkeypatch.setattr(
        "app.core.audit.signing.get_or_create_secret",
        lambda key_name, nbytes=32: b"\x03" * 32,
    )
    monkeypatch.setattr("app.core.audit.signing.used_keystore", lambda: True)

    store = InMemoryCheckpointStore()
    signer = CertificateSigner()
    db_path = tmp_path / "audit.sqlite3"
    ledger = AuditLedger(db_path, hmac_key=_TEST_KEY, signer=signer, checkpoints=store)
    for idx in range(3):
        ledger.append_entry("file_erase", f"/tmp/{idx}.txt", {"result": "PASS"})
    ledger.close()

    conn = sqlite3.connect(str(db_path))
    conn.execute("DROP TRIGGER IF EXISTS prevent_audit_delete")
    conn.execute("DELETE FROM audit_entries WHERE entry_id = 3")
    conn.commit()
    conn.close()

    reopened = AuditLedger(db_path, hmac_key=_TEST_KEY, signer=signer, checkpoints=store)
    result = export_ledger_report(reopened, tmp_path / "reports")
    reopened.close()

    assert result.report.summary["chain_status"] == "BROKEN"
    assert result.report.summary["entries_count"] == 2
    assert "deleted" in result.report.summary["verification_reason"]


def test_empty_ledger_export(tmp_path):
    ledger = AuditLedger(tmp_path / "audit.sqlite3", hmac_key=_TEST_KEY)
    result = export_ledger_report(ledger, tmp_path / "reports")

    assert result.json_path.is_file()
    assert result.pdf_path.is_file()
    data = json.loads(result.json_path.read_text(encoding="utf-8"))
    assert data["summary"]["chain_status"] == "INTACT"
    assert data["summary"]["entries_count"] == 0
    assert data["sections"][0]["rows"] == []
    assert "empty" in data["notice"].lower()

    entries = ledger.get_entries()
    assert len(entries) == 1
    assert entries[0].action == ACTION_REPORT_EXPORT
    assert entries[0].payload["entries_exported"] == 0
    ledger.close()


def test_exporting_a_truncated_ledger_does_not_re_approve_it(tmp_path, monkeypatch):
    """The export appends its own audit entry, which re-signs the checkpoint.
    That must not turn a truncated ledger back into an 'intact' one."""
    pytest.importorskip("cryptography")
    monkeypatch.setattr(
        "app.core.audit.signing.get_or_create_secret",
        lambda key_name, nbytes=32: b"\x03" * 32,
    )
    monkeypatch.setattr("app.core.audit.signing.used_keystore", lambda: True)
    store = InMemoryCheckpointStore()
    signer = CertificateSigner()
    db_path = tmp_path / "audit.sqlite3"
    ledger = AuditLedger(db_path, hmac_key=_TEST_KEY, signer=signer, checkpoints=store)
    for idx in range(3):
        ledger.append_entry("file_erase", f"/tmp/{idx}.txt", {"result": "PASS"})
    ledger.close()

    conn = sqlite3.connect(str(db_path))
    conn.execute("DROP TRIGGER IF EXISTS prevent_audit_delete")
    conn.execute("DELETE FROM audit_entries WHERE entry_id = 3")
    conn.commit()
    conn.close()

    reopened = AuditLedger(db_path, hmac_key=_TEST_KEY, signer=signer, checkpoints=store)
    export_ledger_report(reopened, tmp_path / "reports")
    assert reopened.verify_chain().ok is False
    reopened.close()
