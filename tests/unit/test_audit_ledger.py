import json
import sqlite3

import pytest

from app.core.audit.ledger import AuditLedger

# Fixed test-only key: keeps these tests hermetic and avoids touching the
# real OS keystore (which AuditLedger uses by default — see keystore.py).
_TEST_KEY = b"test-only-fixed-key-not-for-production"


@pytest.fixture()
def ledger(tmp_path):
    led = AuditLedger(tmp_path / "audit.sqlite3", hmac_key=_TEST_KEY)
    yield led
    led.close()


def test_empty_chain_is_valid(ledger):
    result = ledger.verify_chain()
    assert result.ok
    assert result.entries_checked == 0


def test_appended_entries_form_a_valid_chain(ledger):
    ledger.append_entry("file_erase", "/tmp/a.txt", {"standard": "single_pass_zero"})
    ledger.append_entry("file_erase", "/tmp/b.txt", {"standard": "single_pass_zero"})
    ledger.append_entry("recovery_scan", "image.img", {"candidates_found": 3})

    entries = ledger.get_entries()
    assert len(entries) == 3
    assert entries[0].prev_hash == "0" * 64
    assert entries[1].prev_hash == entries[0].entry_hash
    assert entries[2].prev_hash == entries[1].entry_hash

    result = ledger.verify_chain()
    assert result.ok
    assert result.entries_checked == 3


def test_tampering_with_a_past_entry_is_detected(ledger, tmp_path):
    ledger.append_entry("file_erase", "/tmp/a.txt", {"standard": "single_pass_zero"})
    ledger.append_entry("file_erase", "/tmp/b.txt", {"standard": "single_pass_zero"})
    ledger.close()

    db_path = tmp_path / "audit.sqlite3"
    conn = sqlite3.connect(str(db_path))
    # The append-only triggers block UPDATE through normal SQL — drop them
    # here to simulate
    # an attacker with direct file-level access bypassing that app-level
    # control, which is the documented limitation verify_chain() still has
    # to catch via the hash chain itself.
    conn.execute("DROP TRIGGER IF EXISTS prevent_audit_update")
    conn.execute(
        "UPDATE audit_entries SET payload = ? WHERE entry_id = 1",
        (json.dumps({"standard": "TAMPERED"}),),
    )
    conn.commit()
    conn.close()

    reopened = AuditLedger(db_path, hmac_key=_TEST_KEY)
    result = reopened.verify_chain()
    reopened.close()

    assert not result.ok
    assert result.broken_at_entry_id == 1
    assert "modified" in result.reason


def test_ledger_created_before_mac_tags_still_opens_and_verifies(tmp_path):
    db_path = tmp_path / "old_audit.sqlite3"
    conn = sqlite3.connect(str(db_path))
    conn.execute(
        "CREATE TABLE audit_entries (entry_id INTEGER PRIMARY KEY AUTOINCREMENT, timestamp TEXT NOT NULL, "
        "actor TEXT NOT NULL, action TEXT NOT NULL, target TEXT NOT NULL, payload TEXT NOT NULL, "
        "prev_hash TEXT NOT NULL, entry_hash TEXT NOT NULL)"
    )
    conn.commit()
    conn.close()

    ledger = AuditLedger(db_path, hmac_key=_TEST_KEY)
    ledger.append_entry("file_erase", "/tmp/a.txt", {"standard": "single_pass_zero"})
    result = ledger.verify_chain()
    ledger.close()

    assert result.ok
    assert result.entries_checked == 1


def test_default_hmac_key_is_loaded_from_keystore_not_hardcoded(tmp_path, monkeypatch):
    """Regression test for the previously-hardcoded HMAC key: with no explicit
    hmac_key, AuditLedger must ask keystore.get_or_create_secret() for it
    rather than falling back to a fixed literal baked into ledger.py."""
    calls = []

    def fake_get_or_create_secret(key_name, nbytes=32):
        calls.append((key_name, nbytes))
        return b"secret-from-keystore-not-a-literal-in-source"

    monkeypatch.setattr("app.core.audit.ledger.get_or_create_secret", fake_get_or_create_secret)

    led = AuditLedger(tmp_path / "audit.sqlite3")
    try:
        assert calls == [("hmac-ratchet-key", 32)]
        assert led._initial_key == b"secret-from-keystore-not-a-literal-in-source"
    finally:
        led.close()


def test_stripping_a_mac_tag_after_a_tagged_entry_is_detected(tmp_path):
    db_path = tmp_path / "audit.sqlite3"
    led = AuditLedger(db_path, hmac_key=_TEST_KEY)
    for name in ("a", "b", "c"):
        led.append_entry("file_erase", f"/tmp/{name}.txt", {"standard": "single_pass_zero"})
    led.close()

    conn = sqlite3.connect(str(db_path))
    conn.execute("DROP TRIGGER IF EXISTS prevent_audit_update")
    conn.execute("UPDATE audit_entries SET mac_tag = NULL WHERE entry_id = 3")
    conn.commit()
    conn.close()

    reopened = AuditLedger(db_path, hmac_key=_TEST_KEY)
    result = reopened.verify_chain()
    reopened.close()
    assert not result.ok
    assert result.broken_at_entry_id == 3


def test_untagged_prefix_then_tagged_entries_verifies(tmp_path):
    """Legacy rows with no MAC are tolerated only as a leading prefix."""
    from app.core.audit.models import GENESIS_HASH, AuditEntry

    db_path = tmp_path / "old.sqlite3"
    conn = sqlite3.connect(str(db_path))
    conn.execute(
        "CREATE TABLE audit_entries (entry_id INTEGER PRIMARY KEY AUTOINCREMENT, "
        "timestamp TEXT NOT NULL, actor TEXT NOT NULL, action TEXT NOT NULL, "
        "target TEXT NOT NULL, payload TEXT NOT NULL, prev_hash TEXT NOT NULL, "
        "entry_hash TEXT NOT NULL)"
    )
    legacy = AuditEntry.create(
        action="file_erase",
        target="/tmp/legacy.txt",
        payload={"standard": "single_pass_zero"},
        actor="user",
        prev_hash=GENESIS_HASH,
    )
    conn.execute(
        "INSERT INTO audit_entries (timestamp, actor, action, target, payload, prev_hash, entry_hash) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            legacy.timestamp,
            legacy.actor,
            legacy.action,
            legacy.target,
            json.dumps(legacy.payload, sort_keys=True),
            legacy.prev_hash,
            legacy.entry_hash,
        ),
    )
    conn.commit()
    conn.close()

    led = AuditLedger(db_path, hmac_key=_TEST_KEY)
    led.append_entry("file_erase", "/tmp/new.txt", {"standard": "single_pass_zero"})
    result = led.verify_chain()
    led.close()

    assert result.ok
    assert result.untagged_prefix_len == 1
    assert not result.completeness_verified


@pytest.fixture()
def anchored(tmp_path, monkeypatch):
    """A ledger with a working signed checkpoint that never touches the keystore."""
    from app.core.audit.checkpoint import InMemoryCheckpointStore
    from app.core.audit.signing import CertificateSigner

    monkeypatch.setattr(
        "app.core.audit.signing.get_or_create_secret",
        lambda key_name, nbytes=32: b"\x01" * 32,
    )
    monkeypatch.setattr("app.core.audit.signing.used_keystore", lambda: True)
    store = InMemoryCheckpointStore()

    def _open(db_path):
        return AuditLedger(db_path, hmac_key=_TEST_KEY, signer=CertificateSigner(), checkpoints=store)

    return _open


def test_truncating_the_ledger_is_detected(tmp_path, anchored):
    db = tmp_path / "audit.sqlite3"
    led = anchored(db)
    for i in range(5):
        led.append_entry("file_erase", f"/tmp/{i}", {"standard": "single_pass_zero"})
    assert led.verify_chain().completeness_verified
    led.close()

    conn = sqlite3.connect(str(db))
    conn.execute("DROP TRIGGER IF EXISTS prevent_audit_delete")
    conn.execute("DELETE FROM audit_entries WHERE entry_id > 3")
    conn.commit()
    conn.close()

    reopened = anchored(db)
    result = reopened.verify_chain()
    reopened.close()
    assert not result.ok
    assert "deleted" in result.reason


def test_stripping_every_mac_tag_and_rewriting_is_detected(tmp_path, anchored):
    """The attack M1 cannot catch: NULL every tag, rewrite the payloads and
    recompute the chain. An all-NULL ledger is a legal legacy prefix, so only
    the signed head pin catches it."""
    from app.core.audit.models import GENESIS_HASH, AuditEntry

    db = tmp_path / "audit.sqlite3"
    led = anchored(db)
    for i in range(3):
        led.append_entry("file_erase", f"/tmp/{i}", {"standard": "single_pass_zero"})
    led.close()

    conn = sqlite3.connect(str(db))
    conn.execute("DROP TRIGGER IF EXISTS prevent_audit_update")
    prev = GENESIS_HASH
    for eid in (1, 2, 3):
        forged = AuditEntry.create(
            action="file_erase",
            target=f"/tmp/forged_{eid}",
            payload={"standard": "dod_5220_22_m"},
            actor="user",
            prev_hash=prev,
        )
        conn.execute(
            "UPDATE audit_entries SET timestamp = ?, target = ?, payload = ?, prev_hash = ?, "
            "entry_hash = ?, mac_tag = NULL WHERE entry_id = ?",
            (
                forged.timestamp,
                forged.target,
                json.dumps(forged.payload, sort_keys=True),
                forged.prev_hash,
                forged.entry_hash,
                eid,
            ),
        )
        prev = forged.entry_hash
    conn.commit()
    conn.close()

    reopened = anchored(db)
    result = reopened.verify_chain()
    reopened.close()
    assert not result.ok
    assert "rewritten" in result.reason
