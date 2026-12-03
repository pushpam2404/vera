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


class _FakeKeyringModule:
    """Hermetic in-memory keyring keyed by (service, username)."""

    class errors:  # noqa: N801 - mirrors keyring.errors namespace
        class KeyringError(Exception):
            pass

    def __init__(self) -> None:
        self.store: dict[tuple[str, str], str] = {}

    def get_password(self, service: str, username: str) -> str | None:
        return self.store.get((service, username))

    def set_password(self, service: str, username: str, password: str) -> None:
        self.store[(service, username)] = password


@pytest.fixture()
def fake_keyring(tmp_path, monkeypatch):
    """Install an in-memory keyring so KeystoreCheckpointStore never touches the OS keystore."""
    import sys
    import types

    kr = _FakeKeyringModule()
    fake_mod = types.SimpleNamespace(
        get_password=kr.get_password,
        set_password=kr.set_password,
        errors=kr.errors,
    )
    monkeypatch.setitem(sys.modules, "keyring", fake_mod)
    monkeypatch.setitem(sys.modules, "keyring.errors", kr.errors)
    monkeypatch.setattr("app.config.settings.DATA_DIR", tmp_path)
    monkeypatch.setattr(
        "app.core.audit.signing.get_or_create_secret",
        lambda key_name, nbytes=32: b"\x02" * 32,
    )
    monkeypatch.setattr("app.core.audit.signing.used_keystore", lambda: True)
    return kr


def _open_keystore_ledger(db_path):
    from app.core.audit.checkpoint import KeystoreCheckpointStore
    from app.core.audit.signing import CertificateSigner

    return AuditLedger(
        db_path,
        hmac_key=_TEST_KEY,
        signer=CertificateSigner(),
        checkpoints=KeystoreCheckpointStore(db_path=db_path),
    )


def test_two_ledgers_at_different_paths_do_not_interfere(tmp_path, fake_keyring):
    from app.core.audit.checkpoint import checkpoint_key_for
    from app.core.audit.keystore import _SERVICE_NAME

    db_a = tmp_path / "ledger_a.sqlite3"
    db_b = tmp_path / "ledger_b.sqlite3"
    db_empty = tmp_path / "ledger_empty.sqlite3"

    led_a = _open_keystore_ledger(db_a)
    led_a.append_entry("file_erase", "/tmp/a1.txt", {"result": "PASS"})
    head_a = led_a.append_entry("file_erase", "/tmp/a2.txt", {"result": "PASS"})
    led_a.close()

    led_b = _open_keystore_ledger(db_b)
    head_b = led_b.append_entry("file_erase", "/tmp/b1.txt", {"result": "PASS"})
    led_b.close()

    reopened_a = _open_keystore_ledger(db_a)
    reopened_b = _open_keystore_ledger(db_b)
    reopened_empty = _open_keystore_ledger(db_empty)
    try:
        res_a = reopened_a.verify_chain()
        res_b = reopened_b.verify_chain()
        res_empty = reopened_empty.verify_chain()

        assert res_a.ok and res_a.completeness_verified and res_a.entries_checked == 2
        assert res_b.ok and res_b.completeness_verified and res_b.entries_checked == 1
        assert res_empty.ok and not res_empty.completeness_verified and res_empty.entries_checked == 0

        assert reopened_a.current_checkpoint().head_hash == head_a.entry_hash
        assert reopened_b.current_checkpoint().head_hash == head_b.entry_hash
        assert checkpoint_key_for(db_a) != checkpoint_key_for(db_b)
        assert (_SERVICE_NAME, checkpoint_key_for(db_a)) in fake_keyring.store
        assert (_SERVICE_NAME, checkpoint_key_for(db_b)) in fake_keyring.store
    finally:
        reopened_a.close()
        reopened_b.close()
        reopened_empty.close()


def test_emptying_or_deleting_ledger_at_same_path_is_detected(tmp_path, fake_keyring):
    db_path = tmp_path / "audit.sqlite3"
    led = _open_keystore_ledger(db_path)
    led.append_entry("file_erase", "/tmp/a.txt", {"result": "PASS"})
    led.append_entry("file_erase", "/tmp/b.txt", {"result": "PASS"})
    assert led.verify_chain().completeness_verified
    led.close()

    # 1. Emptying all rows in place at the same path must fail verification.
    conn = sqlite3.connect(str(db_path))
    conn.execute("DROP TRIGGER IF EXISTS prevent_audit_delete")
    conn.execute("DELETE FROM audit_entries")
    conn.commit()
    conn.close()

    emptied = _open_keystore_ledger(db_path)
    res_empty = emptied.verify_chain()
    emptied.close()
    assert not res_empty.ok
    assert "deleted" in res_empty.reason

    # 2. Deleting the SQLite file completely and recreating at the same path must also fail.
    for suffix in ("", "-wal", "-shm"):
        p = tmp_path / f"audit.sqlite3{suffix}"
        if p.exists():
            p.unlink()

    recreated = _open_keystore_ledger(db_path)
    res_deleted = recreated.verify_chain()
    recreated.close()
    assert not res_deleted.ok
    assert "deleted" in res_deleted.reason


def test_matching_legacy_checkpoint_is_adopted(tmp_path, fake_keyring):
    from app.core.audit.checkpoint import (
        _CHECKPOINT_KEY,
        KeystoreCheckpointStore,
        LedgerCheckpoint,
        checkpoint_key_for,
        sign_checkpoint,
    )
    from app.core.audit.keystore import _SERVICE_NAME
    from app.core.audit.signing import CertificateSigner

    db_path = tmp_path / "legacy_ledger.sqlite3"
    # Write 2 entries without writing a per-ledger checkpoint.
    led = AuditLedger(db_path, hmac_key=_TEST_KEY)
    led.append_entry("file_erase", "/tmp/1.txt", {"result": "PASS"})
    head = led.append_entry("file_erase", "/tmp/2.txt", {"result": "PASS"})
    led.close()

    # Seed only the legacy unprefixed checkpoint in the fake keyring.
    cp = sign_checkpoint(
        LedgerCheckpoint(
            entry_count=2,
            head_hash=head.entry_hash,
            issued_at="2026-12-01T00:00:00+00:00",
        ),
        CertificateSigner(),
    )
    KeystoreCheckpointStore(_CHECKPOINT_KEY).put(cp)
    assert (_SERVICE_NAME, checkpoint_key_for(db_path)) not in fake_keyring.store

    reopened = _open_keystore_ledger(db_path)
    try:
        res = reopened.verify_chain()
        assert res.ok is True
        assert res.completeness_verified is True
        assert reopened.current_checkpoint() is not None
        assert reopened.current_checkpoint().head_hash == head.entry_hash
        # Adopted under per-ledger key, and legacy key is never deleted.
        assert (_SERVICE_NAME, checkpoint_key_for(db_path)) in fake_keyring.store
        assert (_SERVICE_NAME, _CHECKPOINT_KEY) in fake_keyring.store
    finally:
        reopened.close()


def test_mismatched_legacy_checkpoint_is_ignored(tmp_path, fake_keyring, caplog):
    import logging

    from app.core.audit.checkpoint import (
        _CHECKPOINT_KEY,
        KeystoreCheckpointStore,
        LedgerCheckpoint,
        checkpoint_key_for,
        sign_checkpoint,
    )
    from app.core.audit.keystore import _SERVICE_NAME
    from app.core.audit.signing import CertificateSigner

    # Seed a valid legacy checkpoint belonging to some other 1-entry ledger.
    foreign_cp = sign_checkpoint(
        LedgerCheckpoint(
            entry_count=1,
            head_hash="f" * 64,
            issued_at="2026-12-01T00:00:00+00:00",
        ),
        CertificateSigner(),
    )
    KeystoreCheckpointStore(_CHECKPOINT_KEY).put(foreign_cp)

    # 1. Empty ledger: entry_count mismatch -> ignored, chain ok, completeness unverified.
    empty_db = tmp_path / "empty.sqlite3"
    led_empty = _open_keystore_ledger(empty_db)
    try:
        with caplog.at_level(logging.WARNING):
            res = led_empty.verify_chain()
        assert res.ok is True
        assert res.completeness_verified is False
        assert led_empty.current_checkpoint() is None
        assert "entry_count mismatch" in caplog.text
        assert (_SERVICE_NAME, checkpoint_key_for(empty_db)) not in fake_keyring.store
        assert (_SERVICE_NAME, _CHECKPOINT_KEY) in fake_keyring.store
    finally:
        led_empty.close()

    # 2. One-entry ledger with a different head_hash -> head_hash mismatch -> ignored.
    caplog.clear()
    other_db = tmp_path / "other.sqlite3"
    raw_led = AuditLedger(other_db, hmac_key=_TEST_KEY)
    only_entry = raw_led.append_entry("file_erase", "/tmp/only.txt", {"result": "PASS"})
    raw_led.close()

    led_other = _open_keystore_ledger(other_db)
    try:
        with caplog.at_level(logging.WARNING):
            res = led_other.verify_chain()
        assert res.ok is True
        assert res.completeness_verified is False
        assert led_other.current_checkpoint() is None
        assert "head_hash mismatch" in caplog.text
        assert (_SERVICE_NAME, checkpoint_key_for(other_db)) not in fake_keyring.store
        assert (_SERVICE_NAME, _CHECKPOINT_KEY) in fake_keyring.store
    finally:
        led_other.close()

    # 3. Invalid-signature legacy checkpoint -> ignored.
    caplog.clear()
    KeystoreCheckpointStore(_CHECKPOINT_KEY).put(
        LedgerCheckpoint(
            entry_count=1,
            head_hash=only_entry.entry_hash,
            issued_at="2026-12-01T00:00:00+00:00",
            signature="00" * 64,
            public_key=CertificateSigner().public_key_b64(),
        )
    )
    led_bad_sig = _open_keystore_ledger(other_db)
    try:
        with caplog.at_level(logging.WARNING):
            res = led_bad_sig.verify_chain()
        assert res.ok is True
        assert res.completeness_verified is False
        assert "invalid signature" in caplog.text
    finally:
        led_bad_sig.close()
