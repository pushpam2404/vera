"""Persistent, OS-keystore-backed secret storage for the audit ledger.

Secrets (the HMAC ratchet key, the Ed25519 signing seed) are generated once
per machine/user and stored in the platform's native credential store via
`keyring` — macOS Keychain, Windows Credential Manager, or a Linux Secret
Service provider. This replaces a fixed value baked into source: anyone
with the source code no longer has the key, only whoever can unlock this
machine's keystore does.

If no keystore backend is available (e.g. a headless Linux box with no
D-Bus/Secret Service session — common on CI runners), this falls back to a
private, mode-0600 file under the app's data directory. That fallback is
still a per-machine generated secret, not a hardcoded one, but it is not
OS-keystore-protected — callers should not claim keystore-backed security
without checking `used_keystore()`.
"""
from __future__ import annotations

import base64
import os
import secrets
import shutil
import stat
from pathlib import Path

from app.utils.logging_setup import get_logger

logger = get_logger(__name__)

_LEGACY_SERVICE_NAME = "SIH149-SecureEraseRecovery"
_SERVICE_NAME = "VERA"

KNOWN_SECRET_KEYS = ("hmac-ratchet-key", "ed25519-signing-seed")
KNOWN_BLOB_KEYS = ("ledger-head-checkpoint",)

# Set by get_or_create_secret() to record which backend served the most
# recent call — surfaced via used_keystore() so callers (and docs/certs)
# can state plainly whether the key is OS-keystore-protected.
_last_used_keystore: bool | None = None


def used_keystore() -> bool | None:
    """Whether the most recent get_or_create_secret() call used the OS
    keystore (True) or the file fallback (False). None if never called."""
    return _last_used_keystore


def _fallback_path(key_name: str) -> Path:
    from app.config.settings import DATA_DIR

    return DATA_DIR / f".{key_name}.key"


def _read_fallback_file(path: Path) -> bytes | None:
    if not path.exists():
        return None
    return base64.b64decode(path.read_text().strip())


def _write_fallback_file(path: Path, value: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(base64.b64encode(value).decode("ascii"))
    try:
        os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
    except OSError:
        pass  # best-effort — some filesystems/platforms don't support POSIX bits


def get_or_create_secret(key_name: str, nbytes: int = 32) -> bytes:
    """Returns a stable per-machine/per-user secret, generating it on first use.

    Tries the OS keystore first; falls back to a private file if no backend
    is available. Never falls back to a fixed value.
    """
    global _last_used_keystore
    try:
        import keyring
        import keyring.errors  # noqa: F401  (imported to fail fast if backend is broken)

        existing = keyring.get_password(_SERVICE_NAME, key_name)
        if existing:
            _last_used_keystore = True
            return base64.b64decode(existing)
        value = secrets.token_bytes(nbytes)
        keyring.set_password(_SERVICE_NAME, key_name, base64.b64encode(value).decode("ascii"))
        _last_used_keystore = True
        return value
    except Exception as exc:  # ImportError, NoKeyringError, or a locked/unavailable backend
        logger.warning(
            "OS keystore unavailable for '%s' (%s) — falling back to a per-user key file. "
            "Still a per-machine generated secret, not a hardcoded one, but not "
            "OS-keystore-protected until a backend is available.",
            key_name, exc,
        )
        _last_used_keystore = False
        path = _fallback_path(key_name)
        existing = _read_fallback_file(path)
        if existing is not None:
            return existing
        value = secrets.token_bytes(nbytes)
        _write_fallback_file(path, value)
        return value


def _blob_fallback_path(name: str) -> Path:
    from app.config.settings import DATA_DIR

    # ':' is illegal in Windows filenames; sanitize while keeping legacy key names unchanged.
    safe_name = name.replace(":", "_")
    return DATA_DIR / f".{safe_name}.blob"


def put_blob(name: str, value: str) -> bool:
    """Store an arbitrary string in the OS keystore (or mode-0600 file fallback).

    Returns True if the OS keystore accepted it, False if stored in the DATA_DIR
    file fallback (or if storage failed). Never raises.
    """
    global _last_used_keystore
    fallback = _blob_fallback_path(name)
    try:
        import keyring
        import keyring.errors  # noqa: F401

        keyring.set_password(_SERVICE_NAME, name, value)
        _last_used_keystore = True
        try:
            fallback.unlink(missing_ok=True)
        except OSError:
            pass
        return True
    except Exception as exc:  # noqa: BLE001 - ImportError, NoKeyringError, size limits, or locked backend
        logger.warning("OS keystore unavailable for blob '%s' (%s) — using file fallback.", name, exc)
        _last_used_keystore = False
        try:
            fallback.parent.mkdir(parents=True, exist_ok=True)
            fallback.write_text(value, encoding="utf-8")
            try:
                os.chmod(fallback, stat.S_IRUSR | stat.S_IWUSR)
            except OSError:
                pass
        except OSError as file_exc:
            logger.warning("Failed to write fallback blob '%s': %s", name, file_exc)
        return False


def get_blob(name: str) -> str | None:
    """Read a string written by put_blob, or None if absent. Never raises."""
    global _last_used_keystore
    try:
        import keyring
        import keyring.errors  # noqa: F401

        existing = keyring.get_password(_SERVICE_NAME, name)
        if existing is not None:
            _last_used_keystore = True
            return existing
    except Exception as exc:  # noqa: BLE001
        logger.warning("OS keystore unavailable reading blob '%s' (%s) — checking file fallback.", name, exc)

    fallback = _blob_fallback_path(name)
    try:
        if fallback.is_file():
            _last_used_keystore = False
            return fallback.read_text(encoding="utf-8")
    except OSError as file_exc:
        logger.warning("Failed to read fallback blob '%s': %s", name, file_exc)
    return None


def _copy_fallback_file(old_path: Path, new_path: Path) -> bool:
    """Copy a private fallback key/blob file if absent at destination, keeping mode 0600."""
    if not old_path.is_file() or new_path.exists():
        return False
    new_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(old_path, new_path)
    try:
        os.chmod(new_path, stat.S_IRUSR | stat.S_IWUSR)
    except OSError:
        pass
    return True


def migrate_legacy_keystore(
    old_data_dir: Path | None = None,
    new_data_dir: Path | None = None,
    *,
    keyring_module=None,
) -> list[str]:
    """One-time, idempotent copy of secrets and blobs from legacy storage to VERA.

    Copies from the legacy OS keyring service and/or legacy DATA_DIR fallback
    files whenever the VERA target lacks an item. Never deletes old copies.
    Returns identifiers of items copied during this call.
    """
    migrated: list[str] = []
    all_items = KNOWN_SECRET_KEYS + KNOWN_BLOB_KEYS

    try:
        if keyring_module is not None:
            kr = keyring_module
        else:
            import keyring as kr  # type: ignore[no-redef]
            import keyring.errors  # noqa: F401
        for item in all_items:
            if kr.get_password(_SERVICE_NAME, item) is not None:
                continue
            legacy_val = kr.get_password(_LEGACY_SERVICE_NAME, item)
            if legacy_val is not None:
                kr.set_password(_SERVICE_NAME, item, legacy_val)
                logger.info(
                    "Migrated keystore item '%s' from '%s' to '%s' (legacy copy kept)",
                    item,
                    _LEGACY_SERVICE_NAME,
                    _SERVICE_NAME,
                )
                migrated.append(f"keyring:{item}")
    except Exception as exc:  # noqa: BLE001 - unavailable or locked keyring backend
        logger.debug("Keyring migration skipped/unavailable (%s)", exc)

    if old_data_dir is not None and new_data_dir is not None and old_data_dir != new_data_dir:
        fallback_names = [f".{k}.key" for k in KNOWN_SECRET_KEYS] + [f".{b}.blob" for b in KNOWN_BLOB_KEYS]
        for fname in fallback_names:
            old_file = old_data_dir / fname
            new_file = new_data_dir / fname
            try:
                if _copy_fallback_file(old_file, new_file):
                    logger.info(
                        "Migrated fallback keystore file '%s' to '%s' (mode 0600, legacy copy kept)",
                        old_file,
                        new_file,
                    )
                    migrated.append(f"fallback:{fname}")
            except OSError as exc:
                logger.warning("Failed to migrate fallback file '%s': %s", old_file, exc)

    return migrated
