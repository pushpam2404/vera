"""Signed head anchor for the audit ledger.

A hash chain proves internal consistency; it cannot prove completeness. Delete
the newest N entries and the remainder is still a valid chain. This module
stores {entry_count, head_hash, issued_at} signed with the machine's Ed25519
key, outside the ledger database, so a truncated or rewritten ledger can be
distinguished from a legitimate short one.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, replace
from pathlib import Path

from app.core.audit.signing import CertificateSigner

_CHECKPOINT_KEY = "ledger-head-checkpoint"


def checkpoint_key_for(db_path: Path | str) -> str:
    """Return the per-ledger keystore key bound to the resolved ledger path."""
    resolved = str(Path(db_path).resolve())
    digest = hashlib.sha256(resolved.encode("utf-8")).hexdigest()[:16]
    return f"{_CHECKPOINT_KEY}:{digest}"


@dataclass(frozen=True)
class LedgerCheckpoint:
    entry_count: int
    head_hash: str
    issued_at: str
    signature: str | None = None
    public_key: str | None = None
    anchor: dict | None = None

    def signed_bytes(self) -> bytes:
        """The exact bytes that are signed. Order is fixed by sort_keys."""
        return json.dumps(
            {
                "entry_count": self.entry_count,
                "head_hash": self.head_hash,
                "issued_at": self.issued_at,
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")

    def verify_signature(self) -> bool:
        if not self.signature or not self.public_key:
            return False
        return CertificateSigner.verify(self.public_key, self.signed_bytes(), self.signature)


class CheckpointStore:
    """Where a checkpoint lives.

    The OS-keystore implementation is the real one; InMemoryCheckpointStore
    exists so the test suite never touches the keystore.
    """

    def put(self, cp: LedgerCheckpoint) -> None:  # pragma: no cover - interface
        raise NotImplementedError

    def get(self) -> LedgerCheckpoint | None:  # pragma: no cover - interface
        raise NotImplementedError

    def get_legacy(self) -> LedgerCheckpoint | None:
        """Optional fallback to an unprefixed legacy checkpoint if present."""
        return None


class KeystoreCheckpointStore(CheckpointStore):
    def __init__(self, key: str | Path | None = None, *, db_path: Path | str | None = None) -> None:
        if isinstance(key, Path):
            self._key = checkpoint_key_for(key)
        elif key is not None:
            self._key = key
        elif db_path is not None:
            self._key = checkpoint_key_for(db_path)
        else:
            self._key = _CHECKPOINT_KEY

    @property
    def key(self) -> str:
        return self._key

    @staticmethod
    def _decode(raw: str | None) -> LedgerCheckpoint | None:
        if not raw:
            return None
        try:
            data = json.loads(raw)
            return LedgerCheckpoint(
                entry_count=int(data["entry_count"]),
                head_hash=str(data["head_hash"]),
                issued_at=str(data["issued_at"]),
                signature=data.get("signature"),
                public_key=data.get("public_key"),
                anchor=data.get("anchor"),
            )
        except (ValueError, TypeError, KeyError):
            return None

    def put(self, cp: LedgerCheckpoint) -> None:
        from app.core.audit.keystore import put_blob

        payload = {
            "entry_count": cp.entry_count,
            "head_hash": cp.head_hash,
            "issued_at": cp.issued_at,
            "signature": cp.signature,
            "public_key": cp.public_key,
            "anchor": cp.anchor,
        }
        put_blob(self._key, json.dumps(payload, sort_keys=True))

    def get(self) -> LedgerCheckpoint | None:
        from app.core.audit.keystore import get_blob

        return self._decode(get_blob(self._key))

    def get_legacy(self) -> LedgerCheckpoint | None:
        if self._key == _CHECKPOINT_KEY:
            return None
        from app.core.audit.keystore import get_blob

        return self._decode(get_blob(_CHECKPOINT_KEY))


class InMemoryCheckpointStore(CheckpointStore):
    def __init__(self) -> None:
        self._cp: LedgerCheckpoint | None = None

    def put(self, cp: LedgerCheckpoint) -> None:
        self._cp = cp

    def get(self) -> LedgerCheckpoint | None:
        return self._cp


def sign_checkpoint(cp: LedgerCheckpoint, signer: CertificateSigner) -> LedgerCheckpoint:
    return replace(cp, signature=signer.sign(cp.signed_bytes()), public_key=signer.public_key_b64())
