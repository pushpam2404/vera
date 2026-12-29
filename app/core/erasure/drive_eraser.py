"""Drive erasure orchestration: safety check -> confirm -> unmount -> write passes ->
verify -> audit -> report.

Every step is mandatory and in this order — nothing here writes to a
device without first passing app.core.devices.safety.assert_safe(), and
nothing is reported as successful without verify_pass() actually reading
data back.
"""
from __future__ import annotations

import errno
import hashlib
import os
import random
import shutil
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from app.config.constants import ACTION_DRIVE_ERASE, ACTION_DRIVE_ERASE_STARTED
from app.config.settings import DATA_DIR
from app.core.audit.ledger import AuditLedger
from app.core.devices.backend_base import DeviceBackend, DeviceInfo
from app.core.devices.fingerprint import fingerprint
from app.core.devices.safety import assert_safe
from app.core.erasure.standards import WipeStandard, get_standard
from app.core.erasure.verifier import VerificationResult, verify_pass
from app.core.erasure.writer import write_pass
from app.utils.logging_setup import get_logger

logger = get_logger(__name__)

ProgressCallback = Callable[[str, int, int], None]  # (pass_label, bytes_written, total_bytes)


class ConfirmationRequiredError(Exception):
    """Raised when a destructive call is made without explicit user confirmation."""


class SimulationModeMismatchError(Exception):
    """Raised when simulation-mode/target-type combination is unsafe or nonsensical."""


class _EraseCancelled(Exception):
    """Internal control-flow signal raised between chunks/blocks when cancel_event is set."""

    def __init__(self, phase: str, bytes_written: int, total_bytes: int) -> None:
        self.phase = phase
        self.bytes_written = bytes_written
        self.total_bytes = total_bytes
        super().__init__(
            f"erase cancelled before completion ({phase}, {bytes_written} of {total_bytes} written)"
        )


class _PercentThrottle:
    """Forwards (label, done, total) progress only when crossing a new whole percent,
    always emitting the first update and the final (100%) update."""

    def __init__(self, cb: ProgressCallback | None) -> None:
        self._cb = cb
        self._last_pct: int | None = None
        self._final_emitted = False

    def __call__(self, label: str, done: int, total: int) -> None:
        if self._cb is None:
            return
        if total <= 0:
            pct = 100
            is_final = True
        else:
            pct = min(100, max(0, (done * 100) // total))
            is_final = done >= total

        if self._last_pct is None or pct > self._last_pct or (is_final and not self._final_emitted):
            self._last_pct = pct
            if is_final:
                self._final_emitted = True
            self._cb(label, done, total)


@dataclass
class DriveEraseResult:
    ok: bool
    device_fingerprint: str
    standard_id: str
    simulation_mode: bool
    effective_target_path: str
    pass_results: list[VerificationResult] = field(default_factory=list)
    error: str | None = None
    audit_entry_id: int | None = None
    prepare_actions: list[str] = field(default_factory=list)
    cancelled: bool = False
    target_file_id: tuple[int, int, int] | None = None  # disk images only, see image_file_id


# macOS answers ENOTTY to F_FULLFSYNC on a raw disk: not supported, as opposed to a failed flush.
_FLUSH_UNSUPPORTED = (errno.ENOTTY, errno.EINVAL, errno.ENOTSUP)


def _flush_and_drop_cache(file_obj) -> None:
    """Flush to media, raising OSError when the flush fails, then drop the OS cache (best effort)."""
    file_obj.flush()
    fd = file_obj.fileno()
    os.fsync(fd)
    try:
        import fcntl
    except ImportError:  # Windows
        fcntl = None
    if hasattr(fcntl, "F_FULLFSYNC"):
        try:
            fcntl.fcntl(fd, fcntl.F_FULLFSYNC)
        except OSError as exc:
            if exc.errno not in _FLUSH_UNSUPPORTED:
                raise
    if hasattr(os, "posix_fadvise") and hasattr(os, "POSIX_FADV_DONTNEED"):
        try:
            os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
        except OSError:
            pass


def image_file_id(target: str | int) -> tuple[int, int, int] | None:
    """(device, inode, size) of a disk image, by path or open descriptor; None if it is gone.

    Shows an image replaced or resized under the wipe. A physical drive has no such identity.
    """
    try:
        info = os.stat(target)
    except OSError:
        return None
    return info.st_dev, info.st_ino, info.st_size


def run_drive_erase(
    info: DeviceInfo,
    backend: DeviceBackend,
    standard_id: str,
    ledger: AuditLedger,
    *,
    simulation_mode: bool = True,
    user_confirmed: bool = False,
    simulation_scratch_dir: Path | None = None,
    progress_cb: ProgressCallback | None = None,
    verify_fraction: float | None = None,
    sampling_policy: str | None = None,
    target_upper_bound: float | None = None,
    random_seed: bytes | None = None,
    cancel_event: threading.Event | None = None,
) -> DriveEraseResult:
    if random_seed is not None and not random_seed:
        raise ValueError("random_seed must not be empty")
    if not user_confirmed:
        raise ConfirmationRequiredError(
            "drive erase refused: explicit user confirmation was not provided"
        )

    assert_safe(info, backend)

    if info.size_bytes <= 0:
        raise ValueError(f"drive erase refused: the size of {info.path} is unknown or zero")

    if not info.is_disk_image and simulation_mode:
        raise SimulationModeMismatchError(
            "simulation mode only applies to disk image targets — turn it off "
            "explicitly to erase a real device, or select a disk image instead"
        )

    standard: WipeStandard = get_standard(standard_id)
    dev_fingerprint = fingerprint(info)
    target_label = f"{info.display_name} ({dev_fingerprint})"
    started_at = datetime.now(timezone.utc).isoformat()
    erase_t0 = time.monotonic()

    started_entry = ledger.append_entry(
        action=ACTION_DRIVE_ERASE_STARTED,
        target=target_label,
        payload={
            "standard": standard.id,
            "simulation_mode": simulation_mode,
            "size_bytes": info.size_bytes,
            "target_path": info.path,
            "started_at": started_at,
        },
    )

    prepare_actions: list[str] = []
    if not info.is_disk_image and not simulation_mode:
        # Raw writes to a disk with mounted volumes fail (EBUSY on macOS) or
        # race the page cache (Linux). Only after assert_safe() has passed.
        prepare_actions = list(backend.prepare_for_raw_write(info))

    effective_path = info.path
    if info.is_disk_image and simulation_mode:
        # DATA_DIR, not the current working directory: launching the app from
        # another folder (or a desktop shortcut) must not scatter scratch copies.
        scratch_dir = simulation_scratch_dir or (DATA_DIR / "simulation")
        scratch_dir.mkdir(parents=True, exist_ok=True)
        effective_path = str(scratch_dir / f"{dev_fingerprint}-{int(time.time())}.img")
        shutil.copyfile(info.path, effective_path)
        logger.info("simulation mode: wiping scratch copy %s (original untouched)", effective_path)

    pass_results: list[VerificationResult] = []
    pass_timings: list[tuple[float, float]] = []
    error: str | None = None
    cancelled = False
    target_file_id: tuple[int, int, int] | None = None
    try:
        raw_context = open(effective_path, "r+b") if info.is_disk_image else backend.open_raw(info, "r+b")
        with raw_context as f:
            if info.is_disk_image:
                target_file_id = image_file_id(f.fileno())
                if target_file_id is None or target_file_id[2] != info.size_bytes:
                    raise OSError(f"the image is no longer the {info.size_bytes} bytes it was when selected")
            random_pass_idx = 0
            for wipe_pass in standard.passes:
                if cancel_event is not None and cancel_event.is_set():
                    raise _EraseCancelled(wipe_pass.label, 0, info.size_bytes)
                if wipe_pass.fill == "random":
                    if random_seed is not None:
                        pass_seed = (
                            random_seed
                            if random_pass_idx == 0
                            else hashlib.sha256(
                                random_seed + f":pass:{random_pass_idx}".encode("ascii")
                            ).digest()
                        )
                    else:
                        # Fresh random seed per random pass so passes are never identical.
                        pass_seed = os.urandom(32)
                    random_pass_idx += 1
                else:
                    pass_seed = None
                f.seek(0)
                write_t0 = time.monotonic()
                bytes_written_in_pass = 0
                write_throttle = _PercentThrottle(progress_cb)

                def _on_write_progress(
                    written: int,
                    total: int,
                    label: str = wipe_pass.label,
                    throttle: _PercentThrottle = write_throttle,
                ) -> None:
                    nonlocal bytes_written_in_pass
                    bytes_written_in_pass = written
                    if cancel_event is not None and cancel_event.is_set():
                        raise _EraseCancelled(label, written, total)
                    throttle(label, written, total)
                    if cancel_event is not None and cancel_event.is_set():
                        raise _EraseCancelled(label, written, total)

                algo = write_pass(
                    f,
                    info.size_bytes,
                    wipe_pass.fill,
                    progress_cb=(
                        _on_write_progress if (progress_cb is not None or cancel_event is not None) else None
                    ),
                    seed=pass_seed,
                )
                bytes_written_in_pass = info.size_bytes
                _flush_and_drop_cache(f)
                write_s = round(time.monotonic() - write_t0, 1)

                verify_label = f"verify {wipe_pass.label}"
                if cancel_event is not None and cancel_event.is_set():
                    raise _EraseCancelled(verify_label, bytes_written_in_pass, info.size_bytes)

                f.seek(0)
                pass_rng = random.Random(int.from_bytes(os.urandom(8), "big"))
                verify_t0 = time.monotonic()
                verify_throttle = _PercentThrottle(progress_cb)

                def _on_verify_progress(
                    checked: int,
                    total: int,
                    label: str = verify_label,
                    throttle: _PercentThrottle = verify_throttle,
                    written_bytes: int = bytes_written_in_pass,
                ) -> None:
                    if cancel_event is not None and cancel_event.is_set():
                        raise _EraseCancelled(label, written_bytes, info.size_bytes)
                    throttle(label, checked, total)
                    if cancel_event is not None and cancel_event.is_set():
                        raise _EraseCancelled(label, written_bytes, info.size_bytes)

                verification = verify_pass(
                    f,
                    info.size_bytes,
                    wipe_pass.fill,
                    seed=pass_seed,
                    expected_algorithm=algo,
                    rng=pass_rng,
                    verify_fraction=verify_fraction,
                    sampling_policy=sampling_policy,
                    target_upper_bound=target_upper_bound,
                    progress_cb=(
                        _on_verify_progress if (progress_cb is not None or cancel_event is not None) else None
                    ),
                )
                verify_s = round(time.monotonic() - verify_t0, 1)
                pass_results.append(verification)
                pass_timings.append((write_s, verify_s))
                if not verification.ok:
                    detail = f": {verification.error}" if verification.error else ""
                    error = f"verification failed for pass {wipe_pass.label!r}{detail}"
                    break
            if error is None and target_file_id is not None and image_file_id(effective_path) != target_file_id:
                error = "the image was replaced or resized during the erase"
    except _EraseCancelled as exc:
        cancelled = True
        error = str(exc)
    except PermissionError as exc:
        error = (
            f"permission denied during erasure: {exc}. Raw device writes need elevated rights "
            "(Administrator on Windows, root/sudo on Linux and macOS)."
        )
    except OSError as exc:
        error = f"I/O error during erasure: {exc}"

    finished_at = datetime.now(timezone.utc).isoformat()
    duration_s = round(time.monotonic() - erase_t0, 1)
    ok = error is None
    result_label = "CANCELLED" if cancelled else ("PASS" if ok else "FAIL")

    effective_policy = pass_results[0].sampling_policy if pass_results else (sampling_policy or "capacity_aware")
    effective_target_bound = pass_results[0].target_upper_bound if pass_results else target_upper_bound

    persisted = ledger.append_entry(
        action=ACTION_DRIVE_ERASE,
        target=target_label,
        payload={
            "standard": standard.id,
            "standard_reference": standard.reference,
            "simulation_mode": simulation_mode,
            "effective_target_path": effective_path,
            "size_bytes": info.size_bytes,
            "started_entry_id": started_entry.entry_id,
            "started_at": started_at,
            "finished_at": finished_at,
            "duration_s": duration_s,
            "verify_fraction": verify_fraction,
            "sampling_policy": effective_policy,
            "target_upper_bound": effective_target_bound,
            "prepare_actions": prepare_actions,
            "passes": [
                {
                    "fill_mode": r.fill_mode,
                    "ok": r.ok,
                    "samples_checked": r.samples_checked,
                    "sampled_fraction": r.sampled_fraction,
                    "sampling_policy": r.sampling_policy,
                    "target_upper_bound": r.target_upper_bound,
                    "offsets_checked": r.offsets_checked,
                    "seed_hex": r.seed_hex,
                    "keystream_algorithm": r.keystream_algorithm,
                    "verification_mode": r.verification_mode,
                    "failures": len(r.failures),
                    "total_blocks": r.total_blocks,
                    "coverage_upper_bound": r.coverage_upper_bound,
                    "coverage_confidence": r.coverage_confidence,
                    "coverage_statement": r.coverage_statement,
                    "write_s": write_s,
                    "verify_s": verify_s,
                }
                for r, (write_s, verify_s) in zip(pass_results, pass_timings, strict=True)
            ],
            "result": result_label,
            "error": error,
        },
    )

    return DriveEraseResult(
        ok=ok,
        device_fingerprint=dev_fingerprint,
        standard_id=standard.id,
        simulation_mode=simulation_mode,
        effective_target_path=effective_path,
        pass_results=pass_results,
        error=error,
        audit_entry_id=persisted.entry_id,
        prepare_actions=prepare_actions,
        cancelled=cancelled,
        target_file_id=target_file_id,
    )
