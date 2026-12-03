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
from dataclasses import dataclass
from pathlib import Path

from app.config.constants import ACTION_POST_ERASE_VERIFICATION, CHUNK_SIZE
from app.config.settings import DATA_DIR
from app.core.audit.ledger import AuditLedger
from app.core.devices.backend_base import DeviceBackend, DeviceInfo
from app.core.devices.fingerprint import fingerprint
from app.core.erasure.drive_eraser import DriveEraseResult, ProgressCallback, run_drive_erase
from app.core.recovery.scan_service import ScanSummary, _hash_file, run_recovery_scan
from app.utils.logging_setup import get_logger
from app.utils.subprocess_utils import run

logger = get_logger(__name__)


@dataclass
class VerifiedDriveEraseResult:
    erase: DriveEraseResult
    recovery_check: ScanSummary | None
    recovery_candidates_found: int
    check_performed: bool = False
    verdict: str = "not_performed"  # "clean" | "data_found" | "not_performed"
    scanned_image_path: str | None = None
    scanned_image_sha256: str | None = None


def _dd_block_size_arg(expected_size: int) -> str:
    """Pick a clean dd block size up to 4 MiB that avoids conv=sync padding past expected_size."""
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


def image_device_to_file(source_path: str, dest_path: Path, expected_size: int) -> tuple[Path, str]:
    """Image `source_path` to `dest_path`, verify size, and return `(dest_path, sha256)`."""
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    raw_source = source_path
    if platform.system() == "Darwin" and raw_source.startswith("/dev/disk"):
        raw_source = raw_source.replace("/dev/disk", "/dev/rdisk", 1)

    if shutil.which("dd") is not None:
        bs_arg = _dd_block_size_arg(expected_size)
        result = run(
            ["dd", f"if={raw_source}", f"of={dest_path}", f"bs={bs_arg}", "conv=noerror,sync"],
            timeout=3600.0,
        )
        if not result.ok:
            raise RuntimeError(f"dd imaging failed for {raw_source}: {result.stderr.strip()}")
    else:
        with open(raw_source, "rb") as src, open(dest_path, "wb") as dst:
            while True:
                buf = src.read(CHUNK_SIZE)
                if not buf:
                    break
                dst.write(buf)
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
    random_seed: bytes | None = None,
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
    )

    if simulation_mode:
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
    scanned_image_path: str | None = None
    scanned_image_sha256: str | None = None

    if image_before_scan:
        if progress_cb:
            progress_cb("Imaging target before recovery scan...")
        target_img_dir = image_dir or (output_dir / "images")
        imaged_file, img_sha = image_device_to_file(
            erase_result.effective_target_path,
            target_img_dir / f"{dev_fingerprint}_after.img",
            info.size_bytes,
        )
        scan_source = str(imaged_file)
        scanned_image_path = scan_source
        scanned_image_sha256 = img_sha

    scan_summary = run_recovery_scan(
        source_path=scan_source,
        output_dir=str(output_dir),
        ledger=ledger,
        target_label=target_label,
        progress_cb=progress_cb,
    )

    # Verdict rule lives on ScanSummary (bulk_extractor excluded; see there).
    # Its hits are still logged below as pii_artifacts_found.
    file_candidates = scan_summary.file_candidates
    pii_artifacts = [c for c in scan_summary.candidates if c not in file_candidates]
    file_check_performed = scan_summary.file_check_performed
    verdict = scan_summary.erase_verdict

    payload: dict = {
        "erase_entry_id": erase_entry_id,
        "verdict": verdict,
        "verdict_engines": "file-recovery engines only (bulk_extractor excluded: false positives on random fill)",
        "check_performed": file_check_performed,
        "candidates_found": len(scan_summary.candidates),
        "file_candidates_found": len(file_candidates),
        "pii_artifacts_found": len(pii_artifacts),
        "engines_used": scan_summary.engines_used,
        "engines_unavailable": scan_summary.engines_unavailable,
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
    if erase_entry_id is None:
        payload["erase_entry_link_status"] = "missing"
    if scanned_image_path is not None:
        payload["scanned_image_path"] = scanned_image_path
        payload["scanned_image_sha256"] = scanned_image_sha256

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
    )
