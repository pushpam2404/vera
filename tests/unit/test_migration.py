"""Tests for one-time, idempotent migration from legacy SIH149 state to VERA.

Uses a fake in-memory keyring backend and tmp_path directories — never touches
the real OS keystore or user home directories.
"""
from __future__ import annotations

import builtins
import logging
import os
import stat
import sys
import types

import pytest

from app.config import settings
from app.core.audit import keystore
from app.core.audit.ledger import AuditLedger


class _FakeKeyringModule:
    """In-memory keyring replacement keyed by (service, username)."""

    class errors:  # noqa: N801 - mirrors keyring.errors namespace
        class KeyringError(Exception):
            pass

    def __init__(self, initial: dict[tuple[str, str], str] | None = None) -> None:
        self.store: dict[tuple[str, str], str] = dict(initial or {})

    def get_password(self, service: str, username: str) -> str | None:
        return self.store.get((service, username))

    def set_password(self, service: str, username: str, password: str) -> None:
        self.store[(service, username)] = password


def _block_keyring_import(monkeypatch):
    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name == "keyring" or name.startswith("keyring."):
            raise ImportError("keyring intentionally unavailable")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)


def test_migrate_legacy_data_dir_copies_tree_and_keeps_old(tmp_path, caplog):
    old_base = tmp_path / settings.LEGACY_APP_DIR_NAME
    new_base = tmp_path / settings.APP_DIR_NAME
    (old_base / "data").mkdir(parents=True)
    (old_base / "reports").mkdir(parents=True)
    (old_base / "data" / "audit_ledger.sqlite3").write_bytes(b"sqlite-bytes")
    (old_base / "data" / ".hmac-ratchet-key.key").write_text("aG1hYw==")
    (old_base / "reports" / "rep.pdf").write_bytes(b"%PDF-1.4")

    with caplog.at_level(logging.INFO):
        copied = settings.migrate_legacy_data_dir(old_base=old_base, new_base=new_base)

    assert copied is True
    assert (new_base / "data" / "audit_ledger.sqlite3").read_bytes() == b"sqlite-bytes"
    assert (new_base / "reports" / "rep.pdf").read_bytes() == b"%PDF-1.4"
    # Legacy directory and contents are untouched
    assert (old_base / "data" / "audit_ledger.sqlite3").is_file()
    assert "Migrated legacy data directory" in caplog.text

    if sys.platform != "win32":
        mode = stat.S_IMODE(os.stat(new_base / "data" / ".hmac-ratchet-key.key").st_mode)
        assert mode == (stat.S_IRUSR | stat.S_IWUSR)

    # Idempotent: second run does not overwrite modified files in new_base
    (new_base / "data" / "audit_ledger.sqlite3").write_bytes(b"newer-bytes")
    assert settings.migrate_legacy_data_dir(old_base=old_base, new_base=new_base) is False
    assert (new_base / "data" / "audit_ledger.sqlite3").read_bytes() == b"newer-bytes"


def test_migrate_legacy_keystore_copies_all_items_and_is_idempotent(tmp_path, caplog):
    fake_kr = _FakeKeyringModule(
        {
            (keystore._LEGACY_SERVICE_NAME, "hmac-ratchet-key"): "aG1hYy1zZWNyZXQ=",
            (keystore._LEGACY_SERVICE_NAME, "ed25519-signing-seed"): "ZWQyNTUxOS1zZWVk",
            (keystore._LEGACY_SERVICE_NAME, "ledger-head-checkpoint"): '{"entry_count":2}',
        }
    )

    with caplog.at_level(logging.INFO):
        migrated = keystore.migrate_legacy_keystore(keyring_module=fake_kr)

    assert set(migrated) == {
        "keyring:hmac-ratchet-key",
        "keyring:ed25519-signing-seed",
        "keyring:ledger-head-checkpoint",
    }
    # New service received every item
    assert fake_kr.get_password(keystore._SERVICE_NAME, "hmac-ratchet-key") == "aG1hYy1zZWNyZXQ="
    assert fake_kr.get_password(keystore._SERVICE_NAME, "ed25519-signing-seed") == "ZWQyNTUxOS1zZWVk"
    assert fake_kr.get_password(keystore._SERVICE_NAME, "ledger-head-checkpoint") == '{"entry_count":2}'
    # Old service still retains every item
    assert fake_kr.get_password(keystore._LEGACY_SERVICE_NAME, "hmac-ratchet-key") == "aG1hYy1zZWNyZXQ="
    assert "Migrated keystore item" in caplog.text

    # Idempotency: updating new value must not be overwritten on second migration
    fake_kr.set_password(keystore._SERVICE_NAME, "hmac-ratchet-key", "bmV3LXZhbHVl")
    second = keystore.migrate_legacy_keystore(keyring_module=fake_kr)
    assert second == []
    assert fake_kr.get_password(keystore._SERVICE_NAME, "hmac-ratchet-key") == "bmV3LXZhbHVl"


def test_migrate_fallback_files_preserves_0600_and_never_deletes_old(tmp_path, monkeypatch, caplog):
    _block_keyring_import(monkeypatch)
    old_data = tmp_path / "old_data"
    new_data = tmp_path / "new_data"
    old_data.mkdir()
    new_data.mkdir()

    (old_data / ".hmac-ratchet-key.key").write_text("aG1hYw==")
    (old_data / ".ed25519-signing-seed.key").write_text("ZWQyNTUxOQ==")
    (old_data / ".ledger-head-checkpoint.blob").write_text('{"entry_count":1}')
    # Make old file looser to confirm destination gets 0600
    if sys.platform != "win32":
        os.chmod(old_data / ".hmac-ratchet-key.key", 0o644)

    with caplog.at_level(logging.INFO):
        migrated = keystore.migrate_legacy_keystore(old_data_dir=old_data, new_data_dir=new_data)

    assert set(migrated) == {
        "fallback:.hmac-ratchet-key.key",
        "fallback:.ed25519-signing-seed.key",
        "fallback:.ledger-head-checkpoint.blob",
    }
    assert (new_data / ".hmac-ratchet-key.key").read_text() == "aG1hYw=="
    assert (new_data / ".ed25519-signing-seed.key").read_text() == "ZWQyNTUxOQ=="
    assert (new_data / ".ledger-head-checkpoint.blob").read_text() == '{"entry_count":1}'
    # Old copies remain
    assert (old_data / ".hmac-ratchet-key.key").is_file()
    assert "Migrated fallback keystore file" in caplog.text

    if sys.platform != "win32":
        for fname in (".hmac-ratchet-key.key", ".ed25519-signing-seed.key", ".ledger-head-checkpoint.blob"):
            assert stat.S_IMODE(os.stat(new_data / fname).st_mode) == (stat.S_IRUSR | stat.S_IWUSR)

    # Idempotent: does not overwrite existing files in new_data
    (new_data / ".hmac-ratchet-key.key").write_text("dXBkYXRlZA==")
    assert keystore.migrate_legacy_keystore(old_data_dir=old_data, new_data_dir=new_data) == []
    assert (new_data / ".hmac-ratchet-key.key").read_text() == "dXBkYXRlZA=="


def test_startup_migration_preserves_ledger_chain_and_checkpoint(tmp_path, monkeypatch):
    from app import main as app_main

    fake_kr = _FakeKeyringModule()
    fake_module = types.SimpleNamespace(
        get_password=fake_kr.get_password,
        set_password=fake_kr.set_password,
        errors=fake_kr.errors,
    )
    monkeypatch.setitem(sys.modules, "keyring", fake_module)
    monkeypatch.setitem(sys.modules, "keyring.errors", fake_kr.errors)

    old_base = tmp_path / settings.LEGACY_APP_DIR_NAME
    new_base = tmp_path / settings.APP_DIR_NAME
    old_data = old_base / "data"
    new_data = new_base / "data"
    old_data.mkdir(parents=True)

    # Populate legacy ledger + keyring under the legacy service name (pre-per-ledger
    # key format used the unprefixed "ledger-head-checkpoint" key).
    from app.core.audit.checkpoint import _CHECKPOINT_KEY, KeystoreCheckpointStore, checkpoint_key_for

    monkeypatch.setattr(keystore, "_SERVICE_NAME", keystore._LEGACY_SERVICE_NAME)
    monkeypatch.setattr(settings, "BASE_DIR", old_base)
    monkeypatch.setattr(settings, "DATA_DIR", old_data)
    old_ledger = AuditLedger(old_data / "audit_ledger.sqlite3", checkpoints=KeystoreCheckpointStore())
    old_ledger.append_entry("file_erase", "/tmp/secret.txt", {"result": "PASS"})
    old_ledger.close()

    # Switch settings/keystore to VERA and run startup migration
    monkeypatch.setattr(keystore, "_SERVICE_NAME", "VERA")
    monkeypatch.setattr(settings, "BASE_DIR", new_base)
    monkeypatch.setattr(settings, "DATA_DIR", new_data)
    monkeypatch.setattr(settings, "legacy_base_dir", lambda: old_base)

    app_main.migrate_legacy_state()

    migrated_db = new_data / "audit_ledger.sqlite3"
    migrated_ledger = AuditLedger(migrated_db)
    try:
        res = migrated_ledger.verify_chain()
        assert res.ok is True
        assert res.entries_checked == 1
        assert res.completeness_verified is True
        assert fake_kr.get_password("VERA", checkpoint_key_for(migrated_db)) is not None
        assert fake_kr.get_password("VERA", _CHECKPOINT_KEY) is not None
    finally:
        migrated_ledger.close()
