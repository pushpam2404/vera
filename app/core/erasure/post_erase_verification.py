"""Runs a drive erase, then — for real (non-simulation) erases — an
independent recovery scan against the same target, so the erase's own
"wiped clean" claim is checked by a different code path (a different
engine actually attempting to recover files) rather than only by the
erase's own sampled read-back verification.

Optionally images the target first via `dd` and hashes the image with
`_hash_file`, passing the verified image (never the live device) to the
recovery engines.
"""
from __future__ import annotations

import os
import platform
import shutil
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from app.config.constants import ACTION_POST_ERASE_VERIFICATION, CHUNK_SIZE, VERIFY_POLICY_FULL
from app.config.settings import DATA_DIR
from app.core.audit.ledger import AuditLedger
from app.core.devices.backend_base import DeviceBackend, DeviceInfo
from app.core.devices.fingerprint import fingerprint
from app.core.erasure.drive_eraser import DriveEraseResult, ProgressCallback, image_file_id, run_drive_erase
from app.core.erasure.fill_check import mark_wipe_fill_hits
from app.core.erasure.verifier import VerificationResult, verify_pass
from app.core.recovery.scan_service import EngineRun, ScanSummary, _hash_file, run_recovery_scan
from app.utils.logging_setup import get_logger
from app.utils.subprocess_utils import _NO_WINDOW_FLAGS, run

logger = get_logger(__name__)

_IMAGING_HEADROOM_BYTES = 512 * 1024 * 1024
_IMAGING_PROGRESS_STEP_BYTES = 256 * 1024 * 1024


def _matched_every_block(check: VerificationResult) -> bool:
    return (
        check.ok
        and check.verification_mode in ("exact", "constant")
        and check.coverage_upper_bound == 0.0
        and check.total_blocks > 0
        and check.samples_checked == check.total_blocks
    )


def full_readback_confirmed(erase_result: DriveEraseResult) -> bool:
    """True when the erase passed and its final pass was verified on every block."""
    return erase_result.ok and bool(erase_result.pass_results) and _matched_every_block(erase_result.pass_results[-1])


def every_byte_matched(scan_summary: ScanSummary, erase_result: DriveEraseResult) -> bool:
    """True when every byte of what was scanned is known to be the wipe's fill."""
    if scan_summary.copy_check is not None:
        return _matched_every_block(scan_summary.copy_check)
    return full_readback_confirmed(erase_result)


def readback_ok(scan_summary: ScanSummary, erase_result: DriveEraseResult) -> bool:
    return erase_result.ok and (scan_summary.copy_check is None or scan_summary.copy_check.ok)


def check_copy(image_path: str, erase_result: DriveEraseResult, size_bytes: int) -> VerificationResult | None:
    """Compare every block of the local copy with the final pass's fill; None if the erase failed."""
    if not erase_result.ok or not erase_result.pass_results:
        return None
    final = erase_result.pass_results[-1]
    with open(image_path, "rb") as image:
        return verify_pass(
            image,
            size_bytes,
            final.fill_mode,
            seed=bytes.fromhex(final.seed_hex) if final.seed_hex else None,
            expected_algorithm=final.keystream_algorithm,
            sampling_policy=VERIFY_POLICY_FULL,
        )


def resolve_post_erase_verdict(scan_summary: ScanSummary, erase_result: DriveEraseResult) -> str:
    """Combine the scan with the read-back and the check of the local copy.

    PhotoRec hits shown to be the wipe's own fill are already out of file_candidates.
    "clean" needs every byte compared; a sample alone gives "clean_sampled".
    """
    if scan_summary.file_candidates:
        return "data_found"
    if not erase_result.cancelled and not readback_ok(scan_summary, erase_result):
        return "readback_failed"
    verdict = scan_summary.erase_verdict
    if verdict == "clean" and not every_byte_matched(scan_summary, erase_result):
        return "clean_sampled"
    return verdict


def _file_state(path: Path) -> tuple[int, ...] | None:
    try:
        info = path.stat()
    except OSError:
        return None
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


@dataclass
class VerifiedDriveEraseResult:
    erase: DriveEraseResult
    recovery_check: ScanSummary | None
    recovery_candidates_found: int
    check_performed: bool = False
    verdict: str = "not_performed"  # see resolve_post_erase_verdict
    scanned_image_path: str | None = None
    scanned_image_sha256: str | None = None
    scan_source: str = "device"
    scanned_image_deleted: bool = False


def _dd_block_size_arg(expected_size: int) -> str:
    """Pick a clean dd block size up to 4 MiB that divides expected_size."""
    for size_bytes, mac_label, linux_label in (
        (4 * 1024 * 1024, "4m", "4M"),
        (1024 * 1024, "1m", "1M"),
        (64 * 1024, "64k", "64K"),
        (4096, "4096", "4096"),
        (512, "512", "512"),
    ):
        if expected_size >= size_bytes and expected_size % size_bytes == 0:
            return mac_label if platform.system() == "Darwin" else linux_label
    return "512"


def _run_dd_with_progress(
    cmd: list[str],
    raw_source: str,
    dest_path: Path,
    report_bytes: Callable[[int], None],
    timeout: float = 3600.0,
) -> None:
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        stdin=subprocess.DEVNULL,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=_NO_WINDOW_FLAGS,
    )
    deadline = time.monotonic() + timeout
    try:
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                proc.kill()
                proc.wait()
                raise subprocess.TimeoutExpired(cmd, timeout)
            try:
                proc.wait(timeout=min(0.5, remaining))
                break
            except subprocess.TimeoutExpired:
                try:
                    if dest_path.exists():
                        report_bytes(dest_path.stat().st_size)
                except OSError:
                    pass
        try:
            if dest_path.exists():
                report_bytes(dest_path.stat().st_size)
        except OSError:
            pass
        stderr = proc.stderr.read() if proc.stderr is not None else ""
    finally:
        if proc.stderr is not None:
            proc.stderr.close()
    if proc.returncode != 0:
        raise RuntimeError(f"dd imaging failed for {raw_source}: {stderr.strip()}")


def image_device_to_file(
    source_path: str,
    dest_path: Path,
    expected_size: int,
    progress_cb: ProgressCallback | None = None,
) -> tuple[Path, str]:
    """Image `source_path` to `dest_path`, verify size, and return `(dest_path, sha256)`."""
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    raw_source = source_path
    if platform.system() == "Darwin" and raw_source.startswith("/dev/disk"):
        raw_source = raw_source.replace("/dev/disk", "/dev/rdisk", 1)

    mib = 1024 * 1024
    total_mib = max(1, expected_size // mib) if expected_size > 0 else 0
    last_reported_step = 0

    def _maybe_report(written_bytes: int) -> None:
        nonlocal last_reported_step
        if progress_cb is None or written_bytes <= 0:
            return
        step = written_bytes // _IMAGING_PROGRESS_STEP_BYTES
        if step > last_reported_step:
            last_reported_step = step
            done_mib = written_bytes // mib
            if total_mib > 0:
                progress_cb(f"imaging {done_mib}/{total_mib} MiB")
            else:
                progress_cb(f"imaging {done_mib} MiB")

    if shutil.which("dd") is not None:
        bs_arg = _dd_block_size_arg(expected_size)
        # No conv=noerror: dd would write zeros for unreadable blocks and still exit 0.
        cmd = ["dd", f"if={raw_source}", f"of={dest_path}", f"bs={bs_arg}"]
        if progress_cb is None:
            result = run(cmd, timeout=3600.0)
            if not result.ok:
                raise RuntimeError(f"dd imaging failed for {raw_source}: {result.stderr.strip()}")
        else:
            _run_dd_with_progress(cmd, raw_source, dest_path, _maybe_report, timeout=3600.0)
    else:
        written = 0
        with open(raw_source, "rb") as src, open(dest_path, "wb") as dst:
            while True:
                buf = src.read(CHUNK_SIZE)
                if not buf:
                    break
                dst.write(buf)
                written += len(buf)
                _maybe_report(written)
            dst.flush()
            os.fsync(dst.fileno())

    actual_size = dest_path.stat().st_size
    if expected_size > 0 and actual_size != expected_size:
        raise RuntimeError(
            f"imaged size mismatch for {dest_path}: got {actual_size} bytes, expected {expected_size}"
        )

    sha256_hex, _ = _hash_file(str(dest_path))
    if not sha256_hex:
        raise RuntimeError(f"failed to hash imaged file {dest_path}")
    return dest_path, sha256_hex


def run_verified_drive_erase(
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
    image_before_scan: bool = False,
    image_dir: Path | None = None,
    keep_image: bool = False,
    random_seed: bytes | None = None,
    cancel_event: threading.Event | None = None,
) -> VerifiedDriveEraseResult:
    erase_result = run_drive_erase(
        info,
        backend,
        standard_id,
        ledger,
        simulation_mode=simulation_mode,
        user_confirmed=user_confirmed,
        simulation_scratch_dir=simulation_scratch_dir,
        progress_cb=progress_cb,
        verify_fraction=verify_fraction,
        sampling_policy=sampling_policy,
        target_upper_bound=target_upper_bound,
        random_seed=random_seed,
        cancel_event=cancel_event,
    )

    if simulation_mode or erase_result.cancelled:
        return VerifiedDriveEraseResult(
            erase=erase_result,
            recovery_check=None,
            recovery_candidates_found=0,
            check_performed=False,
            verdict="not_performed",
        )

    if progress_cb:
        progress_cb("Running independent recovery verification...")

    dev_fingerprint = fingerprint(info)
    target_label = f"{info.display_name} ({dev_fingerprint})"

    erase_entry_id = erase_result.audit_entry_id
    if erase_entry_id is None:
        logger.warning(
            "drive_erase result for %s had no audit_entry_id; recording erase_entry_id=None without target lookup",
            target_label,
        )

    output_dir = DATA_DIR / "post_erase_verification" / f"{dev_fingerprint}"
    output_dir.mkdir(parents=True, exist_ok=True)

    scan_source = erase_result.effective_target_path
    scan_source_kind = "device"
    imaged_file: Path | None = None
    scanned_image_path: str | None = None
    scanned_image_sha256: str | None = None
    scanned_image_deleted = False
    imaging_skipped_reason: str | None = None
    scan_summary: ScanSummary | None = None
    copy_check: VerificationResult | None = None
    copy_id: tuple[int, ...] | None = None

    if image_before_scan and not (cancel_event is not None and cancel_event.is_set()):
        target_img_dir = image_dir or (output_dir / "images")
        target_img_dir.mkdir(parents=True, exist_ok=True)
        required_bytes = info.size_bytes + _IMAGING_HEADROOM_BYTES
        free_bytes = shutil.disk_usage(target_img_dir).free
        if free_bytes < required_bytes:
            imaging_skipped_reason = (
                f"insufficient free disk space ({free_bytes} bytes free, need {required_bytes} bytes)"
            )
            if progress_cb:
                progress_cb(
                    "Not enough free disk space to image the drive; scanning it directly (slower, PhotoRec may time out)"
                )
        else:
            if progress_cb:
                progress_cb("Imaging target before recovery scan...")
            image_path = target_img_dir / f"{dev_fingerprint}_after.img"
            try:
                imaged_file, img_sha = image_device_to_file(
                    erase_result.effective_target_path,
                    image_path,
                    info.size_bytes,
                    progress_cb=progress_cb,
                )
                copy_id = _file_state(imaged_file)
                if progress_cb:
                    progress_cb("Comparing the local copy with the wipe's fill...")
                copy_check = check_copy(str(imaged_file), erase_result, info.size_bytes)
            except (RuntimeError, OSError, subprocess.TimeoutExpired) as exc:
                # Not scanned directly instead: PhotoRec can skip unreadable sectors and still exit 0.
                logger.error("imaging %s failed: %s", target_label, exc)
                image_path.unlink(missing_ok=True)
                imaged_file = None
                imaging_skipped_reason = f"imaging failed: {exc}"
                scan_summary = ScanSummary(
                    scan_source, [], [], [], [EngineRun("imaging", "crashed", 0, str(exc))]
                )
            else:
                scan_source = str(imaged_file)
                scan_source_kind = "image"
                scanned_image_path = scan_source
                scanned_image_sha256 = img_sha

    try:
        if scan_summary is None:
            scan_summary = run_recovery_scan(
                source_path=scan_source,
                output_dir=str(output_dir),
                ledger=ledger,
                target_label=target_label,
                progress_cb=progress_cb,
                cancel_event=cancel_event,
            )
            scan_summary.copy_check = copy_check
            mark_wipe_fill_hits(
                scan_summary.candidates,
                scan_source,
                erase_result,
                info.size_bytes,
            )
            if imaged_file is not None and _file_state(imaged_file) != copy_id:
                scan_summary.engine_runs.append(
                    EngineRun("check of the local copy", "crashed", 0, "the local copy changed after it was compared")
                )
        if erase_result.ok and erase_result.target_file_id not in (None, image_file_id(erase_result.effective_target_path)):
            scan_summary.engine_runs.append(
                EngineRun("check of the target image", "crashed", 0, "the image was replaced or resized after the erase")
            )
    finally:
        if imaged_file is not None and not keep_image:
            imaged_file.unlink(missing_ok=True)
            scanned_image_deleted = True

    # Verdict rule lives on ScanSummary (bulk_extractor excluded; see there).
    # Its hits are still logged below as pii_artifacts_found.
    file_candidates = scan_summary.file_candidates
    pii_artifacts = [c for c in scan_summary.candidates if c not in file_candidates and c not in scan_summary.set_aside]
    file_check_performed = scan_summary.file_check_performed
    verdict = resolve_post_erase_verdict(scan_summary, erase_result)

    payload: dict = {
        "erase_entry_id": erase_entry_id,
        "verdict": verdict,
        "verdict_engines": "file-recovery engines only (bulk_extractor excluded: false positives on random fill)",
        "full_readback_confirmed": full_readback_confirmed(erase_result),
        "readback_ok": readback_ok(scan_summary, erase_result),
        "every_byte_matched": every_byte_matched(scan_summary, erase_result),
        "check_performed": file_check_performed,
        "scan_source": scan_source_kind,
        "candidates_found": len(scan_summary.candidates),
        "file_candidates_found": len(file_candidates),
        "pii_artifacts_found": len(pii_artifacts),
        "set_aside_as_wipe_fill": len(scan_summary.set_aside),
        "photorec_hits": [
            {
                "name": c.suggested_name,
                "size_bytes": c.size_bytes,
                "byte_runs": c.engine_metadata.get("byte_runs", []),
                "fill_check": c.fill_check,
            }
            for c in scan_summary.candidates
            if c.source_engine == "photorec"
        ],
        "engines_used": scan_summary.engines_used,
        "engines_unavailable": scan_summary.engines_unavailable,
        "engines_crashed": scan_summary.engines_crashed,
        "engines_skipped": scan_summary.engines_skipped,
        "engine_runs": [
            {
                "name": r.name,
                "status": r.status,
                "candidates_found": r.candidates_found,
                "error": r.error,
            }
            for r in scan_summary.engine_runs
        ],
    }
    if copy_check is not None:
        payload["copy_check"] = {
            "ok": copy_check.ok,
            "blocks_checked": copy_check.samples_checked,
            "total_blocks": copy_check.total_blocks,
            "failures": len(copy_check.failures),
        }
    if erase_entry_id is None:
        payload["erase_entry_link_status"] = "missing"
    if imaging_skipped_reason is not None:
        payload["imaging_skipped_reason"] = imaging_skipped_reason
    if scanned_image_path is not None:
        payload["scanned_image_path"] = scanned_image_path
        payload["scanned_image_sha256"] = scanned_image_sha256
        payload["scanned_image_deleted"] = scanned_image_deleted

    ledger.append_entry(
        action=ACTION_POST_ERASE_VERIFICATION,
        target=target_label,
        payload=payload,
    )

    return VerifiedDriveEraseResult(
        erase=erase_result,
        recovery_check=scan_summary,
        recovery_candidates_found=len(scan_summary.candidates),
        check_performed=file_check_performed,
        verdict=verdict,
        scanned_image_path=scanned_image_path,
        scanned_image_sha256=scanned_image_sha256,
        scan_source=scan_source_kind,
        scanned_image_deleted=scanned_image_deleted,
    )
