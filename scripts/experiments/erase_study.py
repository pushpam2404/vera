"""Repeatable before/after erasure measurement study harness (M8).

Usage:
    .venv/bin/python -m scripts.experiments.erase_study \\
        --device /dev/disk4 \\
        --standard nist_800_88_clear \\
        --out-dir ./study/run-01 \\
        [--full-verify] [--no-image] [--plant N]

NOTE: Study output directories contain forensic disk images (`before.img` /
`after.img`). Keep study directories out of git — `./study/` is listed in
`.git/info/exclude`, never commit raw images.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

from app.config.constants import (
    ACTION_POST_ERASE_VERIFICATION,
    STANDARD_DOD_5220_22_M,
    STANDARD_NIST_800_88_CLEAR,
    STANDARD_SINGLE_PASS_RANDOM,
    STANDARD_SINGLE_PASS_ZERO,
)
from app.core.audit.certificate import CertificateGenerator
from app.core.audit.ledger import AuditLedger
from app.core.devices.enumerator import disk_image_info, get_backend
from app.core.devices.fingerprint import fingerprint
from app.core.devices.safety import assert_safe
from app.core.erasure.drive_eraser import run_drive_erase
from app.core.erasure.post_erase_verification import image_device_to_file
from app.core.recovery.scan_service import run_recovery_scan
from tests.fixtures.fat_image import make_fat16_image_with_deleted_file

_STANDARD_ALIASES = {
    "nist_clear": STANDARD_NIST_800_88_CLEAR,
    "nist_800_88_clear": STANDARD_NIST_800_88_CLEAR,
    "dod": STANDARD_DOD_5220_22_M,
    "dod_5220_22_m": STANDARD_DOD_5220_22_M,
    "zero": STANDARD_SINGLE_PASS_ZERO,
    "single_pass_zero": STANDARD_SINGLE_PASS_ZERO,
    "random": STANDARD_SINGLE_PASS_RANDOM,
    "single_pass_random": STANDARD_SINGLE_PASS_RANDOM,
}


def _plant_on_image(device_path: Path, count: int) -> list[dict]:
    """Write a pure-Python FAT16 image with deleted + kept ground-truth files."""
    if count <= 0:
        return []
    deleted_payload = (
        b"STUDY_GROUND_TRUTH_DELETED_FILE\n" * 64
        + f"planted_count={count}\n".encode("ascii")
    )
    kept_payload = b"STUDY_GROUND_TRUTH_KEPT_FILE\n" * 16
    fixture = make_fat16_image_with_deleted_file(
        str(device_path),
        deleted_content=deleted_payload,
        kept_content=kept_payload,
        deleted_name="STUDYDEL.TXT",
        kept_name="STUDYKPT.TXT",
    )
    return [
        {
            "name": fixture.deleted_file_name,
            "sha256": fixture.deleted_file_sha256,
            "size_bytes": len(deleted_payload),
            "deleted": True,
        },
        {
            "name": fixture.kept_file_name,
            "sha256": hashlib.sha256(kept_payload).hexdigest(),
            "size_bytes": len(kept_payload),
            "deleted": False,
        },
    ]


def _scan_payload_summary(summary) -> dict:
    return {
        # Same rule as the app: only file-recovery engines decide; bulk_extractor
        # PII features are logged but never make the verdict "data_found".
        "verdict": summary.erase_verdict,
        "check_performed": summary.check_performed,
        "candidates_found": len(summary.candidates),
        "engines_used": summary.engines_used,
        "engines_unavailable": summary.engines_unavailable,
        "engine_runs": [
            {
                "name": r.name,
                "status": r.status,
                "candidates_found": r.candidates_found,
                "error": r.error,
            }
            for r in summary.engine_runs
        ],
        "candidate_sha256s": [c.sha256 for c in summary.candidates if c.sha256],
    }


def run_study(
    *,
    device_path: str,
    standard: str,
    out_dir: Path,
    full_verify: bool = False,
    no_image: bool = False,
    plant: int = 0,
    replug_prompt: bool = True,
    hermetic: bool = False,
    random_seed: bytes | None = None,
) -> dict:
    std_id = _STANDARD_ALIASES.get(standard, standard)
    out_dir.mkdir(parents=True, exist_ok=True)
    backend = get_backend()
    target = Path(device_path)
    is_image_target = target.is_file()

    # Step 1: enumerate / resolve info + assert_safe()
    info = disk_image_info(str(target)) if is_image_target else backend.get_device_info(device_path)
    assert_safe(info, backend)

    # Step 2: plant ground truth (disk-image targets only; real USB sticks must
    # be populated/unmounted by the operator or mounted volume before run)
    planted_files: list[dict] = []
    if plant > 0:
        if not is_image_target:
            raise RuntimeError(
                "--plant is supported directly on disk image targets; for physical USB "
                "sticks, plant files on the mounted volume and sync before running the study."
            )
        planted_files = _plant_on_image(target, plant)
        info = disk_image_info(str(target))

    hmac_key = b"study-hermetic-key-not-for-prod" if hermetic else None
    ledger = AuditLedger(out_dir / "audit.sqlite3", hmac_key=hmac_key)
    try:
        if not is_image_target:
            backend.prepare_for_raw_write(info)

        # Step 3: image BEFORE
        before_sha: str | None = None
        if not no_image:
            before_img, before_sha = image_device_to_file(
                info.path, out_dir / "before.img", info.size_bytes
            )
            (out_dir / "before.img.sha256").write_text(f"{before_sha}  before.img\n", encoding="utf-8")
            before_scan_source = str(before_img)
        else:
            before_scan_source = info.path

        # Step 4: recovery scan on before.img (positive control)
        before_summary = run_recovery_scan(
            source_path=before_scan_source,
            output_dir=str(out_dir / "scan_before"),
            ledger=ledger,
            target_label=f"{info.display_name} ({fingerprint(info)}) [before]",
        )
        before_scan_info = _scan_payload_summary(before_summary)
        if planted_files:
            planted_hashes = {p["sha256"] for p in planted_files if p.get("deleted")}
            recovered_hashes = set(before_scan_info["candidate_sha256s"])
            before_scan_info["planted_deleted_recovered"] = sorted(planted_hashes & recovered_hashes)

        # Step 5: erase (simulation_mode=False) with M5 keystream verification
        erase_result = run_drive_erase(
            info,
            backend,
            std_id,
            ledger,
            simulation_mode=False,
            user_confirmed=True,
            verify_fraction=(1.0 if full_verify else None),
            random_seed=random_seed,
        )

        # Step 6: replug (physical devices) + image AFTER
        if not is_image_target and replug_prompt:
            input("Unplug and replug the target device to drop its DRAM cache, then press Enter...")
            info = backend.get_device_info(device_path)
            assert_safe(info, backend)
            backend.prepare_for_raw_write(info)

        after_sha: str | None = None
        if not no_image:
            after_img, after_sha = image_device_to_file(
                info.path, out_dir / "after.img", info.size_bytes
            )
            (out_dir / "after.img.sha256").write_text(f"{after_sha}  after.img\n", encoding="utf-8")
            after_scan_source = str(after_img)
        else:
            after_scan_source = erase_result.effective_target_path

        # Step 7: recovery scan on after.img
        dev_fp = fingerprint(info)
        target_label = f"{info.display_name} ({dev_fp})"
        after_summary = run_recovery_scan(
            source_path=after_scan_source,
            output_dir=str(out_dir / "scan_after"),
            ledger=ledger,
            target_label=target_label,
        )
        after_scan_info = _scan_payload_summary(after_summary)

        ledger.append_entry(
            action=ACTION_POST_ERASE_VERIFICATION,
            target=target_label,
            payload={
                "erase_entry_id": erase_result.audit_entry_id,
                "verdict": after_scan_info["verdict"],
                "check_performed": after_scan_info["check_performed"],
                "candidates_found": after_scan_info["candidates_found"],
                "engines_used": after_scan_info["engines_used"],
                "engines_unavailable": after_scan_info["engines_unavailable"],
                "engine_runs": after_scan_info["engine_runs"],
                "scanned_image_path": after_scan_source if not no_image else None,
                "scanned_image_sha256": after_sha,
            },
        )

        # Step 8: certificate + run.json
        cert_path = out_dir / "certificate.json"
        if hermetic:
            # Avoid hitting the OS keystore during hermetic runs/tests
            from unittest.mock import patch
            from app.core.audit.signing import CertificateSigner

            with (
                patch("app.core.audit.signing.get_or_create_secret", return_value=b"\x07" * 32),
                patch("app.core.audit.signing.used_keystore", return_value=False),
            ):
                signer = CertificateSigner()
        else:
            from app.core.audit.signing import CertificateSigner

            signer = CertificateSigner()

        CertificateGenerator(ledger, "Study Operator", "VERA Study", signer=signer).generate_json_certificate(
            target_label,
            f"{std_id} - {after_scan_info['verdict']}",
            cert_path,
        )

        chain = ledger.verify_chain()
        entries = ledger.get_entries()
        run_data = {
            "device": {
                "path": info.path,
                "display_name": info.display_name,
                "size_bytes": info.size_bytes,
                "model": info.model,
                "serial": info.serial,
                "topology_type": info.topology_type,
                "is_disk_image": info.is_disk_image,
                "fingerprint": dev_fp,
            },
            "standard": std_id,
            "full_verify": full_verify,
            "imaged": not no_image,
            "before_image_sha256": before_sha,
            "after_image_sha256": after_sha,
            "planted_files": planted_files,
            "before_scan": before_scan_info,
            "erase": {
                "ok": erase_result.ok,
                "error": erase_result.error,
                "audit_entry_id": erase_result.audit_entry_id,
                "prepare_actions": erase_result.prepare_actions,
                "passes": [
                    {
                        "fill_mode": r.fill_mode,
                        "ok": r.ok,
                        "samples_checked": r.samples_checked,
                        "offsets_checked": r.offsets_checked,
                        "seed_hex": r.seed_hex,
                        "keystream_algorithm": r.keystream_algorithm,
                        "verification_mode": r.verification_mode,
                        "failures": len(r.failures),
                    }
                    for r in erase_result.pass_results
                ],
            },
            "after_scan": after_scan_info,
            "ledger_entry_ids": [e.entry_id for e in entries],
            "certificate_path": str(cert_path),
            "chain_verification": {
                "ok": chain.ok,
                "entries_checked": chain.entries_checked,
                "untagged_prefix_len": chain.untagged_prefix_len,
                "completeness_verified": chain.completeness_verified,
                "reason": chain.reason,
            },
        }
        (out_dir / "run.json").write_text(json.dumps(run_data, indent=2), encoding="utf-8")
        return run_data
    finally:
        ledger.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run a repeatable before/after erasure study.",
        epilog="Keep output directories out of git (add study/ to .git/info/exclude, not .gitignore).",
    )
    parser.add_argument("--device", required=True, help="Target device path (e.g. /dev/disk4) or disk image")
    parser.add_argument("--standard", default=STANDARD_NIST_800_88_CLEAR, help="Wipe standard id (e.g. nist_clear, dod, single_pass_zero)")
    parser.add_argument("--out-dir", required=True, type=Path, help="Output directory for images, scan artifacts, and run.json")
    parser.add_argument("--full-verify", action="store_true", help="Read back every block during wipe verification (verify_fraction=1.0)")
    parser.add_argument("--no-image", action="store_true", help="Skip dd before/after imaging and scan the target directly")
    parser.add_argument("--plant", type=int, default=0, help="Plant N ground-truth files on a disk-image target before imaging")
    parser.add_argument("--no-replug-prompt", action="store_true", help="Do not wait for physical unplug/replug confirmation")
    parser.add_argument("--hermetic", action="store_true", help="Use an in-memory test key instead of the OS keystore")
    args = parser.parse_args(argv)

    run_data = run_study(
        device_path=args.device,
        standard=args.standard,
        out_dir=args.out_dir,
        full_verify=args.full_verify,
        no_image=args.no_image,
        plant=args.plant,
        replug_prompt=not args.no_replug_prompt,
        hermetic=args.hermetic,
    )
    print(json.dumps(
        {
            "erase_ok": run_data["erase"]["ok"],
            "before_candidates": run_data["before_scan"]["candidates_found"],
            "after_verdict": run_data["after_scan"]["verdict"],
            "after_candidates": run_data["after_scan"]["candidates_found"],
            "run_json": str(args.out_dir / "run.json"),
        },
        indent=2,
    ))
    return 0 if run_data["erase"]["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
