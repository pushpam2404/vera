"""Hash-chained, tamper-evident audit ledger.

Every destructive erasure action and every recovery scan in this app must
be logged through AuditLedger.append_entry() — this is the single funnel
so no operation can bypass the tamper-evident trail. verify_chain() lets
the GUI (and forensic reviewers) confirm the log hasn't been altered or
truncated against the signed head checkpoint.
"""
from __future__ import annotations

import hashlib
import threading
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path

from app.core.audit.checkpoint import (
    CheckpointStore,
    InMemoryCheckpointStore,
    KeystoreCheckpointStore,
    LedgerCheckpoint,
    sign_checkpoint,
)
from app.core.audit.hmac_auth import ForwardSecureAuthenticator
from app.core.audit.keystore import get_or_create_secret
from app.core.audit.models import GENESIS_HASH, AuditEntry
from app.core.audit.signing import CertificateSigner
from app.core.audit.store import AuditStore
from app.core.audit.timestamping import TSAService
from app.utils.logging_setup import get_logger

logger = get_logger(__name__)


@dataclass
class ChainVerificationResult:
    ok: bool
    entries_checked: int
    broken_at_entry_id: int | None = None
    reason: str | None = None
    untagged_prefix_len: int = 0
    completeness_verified: bool = False


class AuditLedger:
    def __init__(
        self,
        db_path: Path,
        hmac_key: bytes | None = None,
        *,
        signer: CertificateSigner | None = None,
        checkpoints: CheckpointStore | None = None,
    ):
        self._lock = threading.RLock()
        self._store = AuditStore(db_path)
        # Loaded from the OS keystore (Keychain / Credential Manager / Secret
        # Service) by default — see keystore.py — with a private-file
        # fallback if no backend is available. Callers (tests, benchmarks)
        # pass an explicit hmac_key to stay hermetic and avoid touching the
        # real OS keystore.
        hermetic = hmac_key is not None
        self._hermetic = hermetic
        self._initial_key = hmac_key if hermetic else get_or_create_secret("hmac-ratchet-key")
        self._authenticator = ForwardSecureAuthenticator(self._initial_key)
        self._tsa = TSAService()

        # Injected wins; otherwise keystore-backed in production (created lazily
        # on first append so read-only / constructor tests stay off the keystore),
        # in-memory in hermetic mode.
        self._signer = signer
        self._checkpoints: CheckpointStore = (
            checkpoints
            if checkpoints is not None
            else (
                InMemoryCheckpointStore()
                if hermetic
                else KeystoreCheckpointStore(db_path=db_path)
            )
        )

        # Fast-forward authenticator state to the last entry
        entries = self._store.all_entries()
        for _ in entries:
            self._authenticator.ratchet()

    def _get_signer(self) -> CertificateSigner | None:
        if self._signer is not None:
            return self._signer
        if self._hermetic:
            return None
        self._signer = CertificateSigner()
        return self._signer

    def append_entry(self, action: str, target: str, payload: dict, actor: str = "user") -> AuditEntry:
        with self._lock:
            prev = self._store.last_entry()
            prev_hash = prev.entry_hash if prev is not None else GENESIS_HASH

            entry = AuditEntry.create(action=action, target=target, payload=payload, actor=actor, prev_hash=prev_hash)

            # Add MAC tag before persisting (AuditEntry is frozen, so replace rather than mutate)
            entry = replace(entry, mac_tag=self._authenticator.generate_mac(entry.entry_hash))
            self._authenticator.ratchet()

            persisted = self._store.append(entry)
            self._write_checkpoint(persisted)
            logger.info("audit: %s target=%s entry_id=%s", action, target, persisted.entry_id)
            return persisted

    def _resolve_checkpoint(
        self,
        *,
        entries: list[AuditEntry] | None = None,
        expected_count: int | None = None,
        expected_head_hash: str | None = None,
        adopt: bool = True,
    ) -> LedgerCheckpoint | None:
        cp = self._checkpoints.get()
        if cp is not None:
            return cp
        legacy = self._checkpoints.get_legacy()
        if legacy is None:
            return None

        if expected_count is None:
            if entries is None:
                entries = self._store.all_entries()
            expected_count = len(entries)
            expected_head_hash = entries[-1].entry_hash if entries else None

        if not legacy.verify_signature():
            logger.warning("ignoring legacy checkpoint: invalid signature")
            return None
        if expected_count == 0 or expected_head_hash is None:
            logger.warning(
                "ignoring legacy checkpoint: entry_count mismatch (checkpoint=%s, ledger=0)",
                legacy.entry_count,
            )
            return None
        if legacy.entry_count != expected_count:
            logger.warning(
                "ignoring legacy checkpoint: entry_count mismatch (checkpoint=%s, ledger=%s)",
                legacy.entry_count,
                expected_count,
            )
            return None
        if legacy.head_hash != expected_head_hash:
            logger.warning(
                "ignoring legacy checkpoint: head_hash mismatch (checkpoint=%s…, ledger=%s…)",
                legacy.head_hash[:12],
                expected_head_hash[:12],
            )
            return None

        if adopt:
            self._checkpoints.put(legacy)
        return legacy

    def _write_checkpoint(self, head: AuditEntry) -> None:
        """Best-effort: a checkpoint failure must never lose an audit entry.
        The entry is already committed at this point."""
        signer = self._get_signer()
        if signer is None or not signer.available:
            return
        try:
            # Never re-sign over evidence of tampering. The previous checkpoint
            # must describe the ledger as it was just before this append (one
            # row fewer, head = this entry's prev_hash). If it doesn't, rows were
            # deleted or rewritten; keep the old checkpoint so verify_chain()
            # keeps reporting it, instead of signing the tampered state as good.
            rows_now = len(self._store.all_entries())
            prev_count = rows_now - 1
            prev_head = head.prev_hash if prev_count > 0 else None
            previous = self._resolve_checkpoint(
                expected_count=prev_count,
                expected_head_hash=prev_head,
                adopt=False,
            )
            if previous is not None and (
                previous.entry_count != prev_count or previous.head_hash != head.prev_hash
            ):
                logger.warning(
                    "ledger no longer matches its signed checkpoint; not re-signing "
                    "(checkpoint: %s rows, head %s…)",
                    previous.entry_count,
                    previous.head_hash[:12],
                )
                return
            cp = LedgerCheckpoint(
                # Row COUNT, not head.entry_id: AUTOINCREMENT ids keep climbing
                # past deletions, which is exactly the attack being detected.
                entry_count=rows_now,
                head_hash=head.entry_hash,
                issued_at=datetime.now(timezone.utc).isoformat(),
            )
            self._checkpoints.put(sign_checkpoint(cp, signer))
        except Exception as exc:  # noqa: BLE001
            logger.warning("could not write ledger checkpoint: %s", exc)

    def current_checkpoint(self) -> LedgerCheckpoint | None:
        with self._lock:
            return self._resolve_checkpoint()

    def anchor_checkpoint(self, tsa: TSAService | None = None) -> dict:
        """Explicit, opt-in RFC 3161 timestamping for the current signed checkpoint."""
        with self._lock:
            cp = self._resolve_checkpoint()
            if cp is None:
                return {"status": "unavailable", "reason": "no signed checkpoint found"}
            digest = hashlib.sha256(cp.signed_bytes()).hexdigest()
            client = tsa or self._tsa
            token = client.get_timestamp_token(digest)
            if token.get("status") == "granted":
                self._checkpoints.put(replace(cp, anchor=token))
            return token

    def timestamp_entry(self, entry: AuditEntry) -> dict:
        """Explicit, opt-in RFC 3161 timestamp request for a single existing entry."""
        return self._tsa.get_timestamp_token(entry.entry_hash)

    def get_entries(self) -> list[AuditEntry]:
        with self._lock:
            return self._store.all_entries()

    def verify_chain(self) -> ChainVerificationResult:
        with self._lock:
            entries = self._store.all_entries()
            expected_prev = GENESIS_HASH
            for entry in entries:
                if entry.prev_hash != expected_prev:
                    return ChainVerificationResult(
                        ok=False,
                        entries_checked=len(entries),
                        broken_at_entry_id=entry.entry_id,
                        reason=(
                            f"entry {entry.entry_id} prev_hash does not match the hash of the "
                            f"preceding entry — chain link broken (possible reorder/deletion)."
                        ),
                    )
                recomputed = entry.recompute_hash()
                if recomputed != entry.entry_hash:
                    return ChainVerificationResult(
                        ok=False,
                        entries_checked=len(entries),
                        broken_at_entry_id=entry.entry_id,
                        reason=(
                            f"entry {entry.entry_id} stored hash does not match its recomputed "
                            f"hash — entry contents were modified after being written."
                        ),
                    )
                expected_prev = entry.entry_hash

            # --- MAC verification ---------------------------------------------
            # A NULL mac_tag is accepted ONLY as an unbroken prefix of untagged
            # rows written before HMAC tags existed. The first tagged entry closes
            # that prefix; a NULL after it means somebody stripped a tag, which is
            # the cheapest way to disable MAC checking entirely (mac_tag is not an
            # input to entry_hash, so the chain alone would still verify).
            verifier = ForwardSecureAuthenticator(self._initial_key)
            legacy_prefix_open = True
            legacy_prefix_len = 0

            for entry in entries:
                if not entry.mac_tag:
                    if not legacy_prefix_open:
                        return ChainVerificationResult(
                            ok=False,
                            entries_checked=len(entries),
                            broken_at_entry_id=entry.entry_id,
                            untagged_prefix_len=legacy_prefix_len,
                            reason=(
                                f"entry {entry.entry_id} has no MAC tag but follows tagged "
                                f"entries — a tag was removed after the entry was written."
                            ),
                        )
                    legacy_prefix_len += 1
                    verifier.ratchet()
                    continue

                legacy_prefix_open = False
                if not verifier.verify_mac(entry.entry_hash, entry.mac_tag):
                    return ChainVerificationResult(
                        ok=False,
                        entries_checked=len(entries),
                        broken_at_entry_id=entry.entry_id,
                        untagged_prefix_len=legacy_prefix_len,
                        reason=(
                            f"entry {entry.entry_id} MAC tag is invalid — entry was altered "
                            f"without the correct MAC ratchet key."
                        ),
                    )
                verifier.ratchet()

            # --- Signed head checkpoint verification --------------------------
            checkpoint = self._resolve_checkpoint(entries=entries)
            if checkpoint is None:
                return ChainVerificationResult(
                    ok=True,
                    entries_checked=len(entries),
                    untagged_prefix_len=legacy_prefix_len,
                    completeness_verified=False,
                    reason=(
                        "no signed checkpoint found — chain is internally consistent "
                        "but completeness is unverified (entries may have been truncated)"
                    ),
                )
            if not checkpoint.verify_signature():
                return ChainVerificationResult(
                    ok=False,
                    entries_checked=len(entries),
                    untagged_prefix_len=legacy_prefix_len,
                    reason="ledger checkpoint signature is invalid",
                )
            if len(entries) < checkpoint.entry_count:
                return ChainVerificationResult(
                    ok=False,
                    entries_checked=len(entries),
                    untagged_prefix_len=legacy_prefix_len,
                    reason=(
                        f"ledger has {len(entries)} entries but the signed checkpoint "
                        f"records {checkpoint.entry_count} — entries were deleted"
                    ),
                )
            pinned = entries[checkpoint.entry_count - 1] if checkpoint.entry_count else None
            if pinned is not None and pinned.entry_hash != checkpoint.head_hash:
                return ChainVerificationResult(
                    ok=False,
                    entries_checked=len(entries),
                    broken_at_entry_id=pinned.entry_id,
                    untagged_prefix_len=legacy_prefix_len,
                    reason=(
                        "entry at the checkpointed position does not match the signed "
                        "head hash — the ledger was rewritten"
                    ),
                )

            return ChainVerificationResult(
                ok=True,
                entries_checked=len(entries),
                untagged_prefix_len=legacy_prefix_len,
                completeness_verified=True,
            )

    def close(self) -> None:
        with self._lock:
            self._store.close()
