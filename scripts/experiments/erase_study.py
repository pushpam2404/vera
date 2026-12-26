"""Repeatable before/after erasure measurement study harness (M8).

Usage:
    .venv/bin/python -m scripts.experiments.erase_study \\
        --device /dev/disk4 \\
        --standard nist_800_88_clear \\
        --out-dir ./study/run-01 \\
        [--full-verify] [--no-image] [--plant N] \\
        [--ground-truth MANIFEST.json] [--replug-timeout 600] [--no-replug-prompt]

Replug wait: on physical targets the study prints a prompt (to stderr) and
polls `list_devices()` until the stick disappears and a device with the same
display_name/model/size_bytes reappears. No keyboard input is needed, so it
works under `sudo -S` (stdin at EOF, no TTY). The disk number may change
(disk4 -> disk5); the re-resolved path is used afterwards and both paths are
recorded in run.json (`device.path_before_replug` / `device.path_after_replug`).
Tested only against a fake backend and disk images; this replug wait has not
yet run against physical hardware.

Ground truth: `--plant N` builds a FAT16 image (disk-image targets only).
For physical sticks, copy files onto the stick first (see
`scripts/tools/make_ground_truth_set.py`) and pass `--ground-truth
OUT/manifest.json`. run.json then lists, for the before and after scans,
which manifest sha256s each engine recovered. Matching is exact SHA-256 of
the recovered bytes only (`match_rule: "exact_sha256"`): a carve that is
padded or truncated (common for PhotoRec on .txt) counts as NOT recovered,
so these numbers are a lower bound.

NOTE: Study output directories contain forensic disk images (`before.img` /
`after.img`). Keep study directories out of git — `./study/` is listed in
`.git/info/exclude`, never commit raw images.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Callable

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
from app.core.erasure.fill_check import mark_wipe_fill_hits
from app.core.erasure.post_erase_verification import (
    check_copy,
    every_byte_matched,
    image_device_to_file,
    resolve_post_erase_verdict,
)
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


class ReplugError(RuntimeError):
    """The replug wait could not identify the target device unambiguously."""


def _same_device(candidate, info) -> bool:
    if candidate.size_bytes != info.size_bytes:
        return False
    if candidate.model != info.model:
        return False
    # macOS falls back to the bare identifier ("disk4") when diskutil reports no
    # MediaName; that name changes on replug, so it can't be used for identity.
    if info.display_name != Path(info.path).name and candidate.display_name != info.display_name:
        return False
    if candidate.serial and info.serial and candidate.serial != info.serial:
        return False
    return True


def wait_for_replug(
    backend,
    info,
    *,
    timeout_s: float = 600.0,
    poll_interval_s: float = 1.0,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
    log=None,
):
    """Wait until `info` disappears and then reappears; return the re-resolved DeviceInfo.

    Identity = same display_name, model and size_bytes (and serial when both
    sides report one). Fails loudly when more than one matching device is
    present before unplugging or after replugging, and when `timeout_s`
    elapses (one deadline covering both phases). Transient `list_devices()`
    errors (diskutil mid-replug) are treated as "not yet".
    """
    log = log or sys.stderr

    def _matches() -> list | None:
        try:
            return [d for d in backend.list_devices() if _same_device(d, info)]
        except Exception:  # noqa: BLE001 - enumeration can fail while the bus settles
            return None

    initial = _matches()
    if initial is not None and len(initial) > 1:
        raise ReplugError(
            f"{len(initial)} devices match {info.display_name!r} ({info.size_bytes} bytes) "
            "before unplugging; remove the others so the replug can be identified."
        )

    print(
        f"[erase_study] Unplug {info.path} ({info.display_name}, {info.size_bytes} bytes) now, "
        f"then plug it back in. Waiting up to {int(timeout_s)} s...",
        file=log,
        flush=True,
    )
    deadline = clock() + timeout_s
    gone = False
    while True:
        found = _matches()
        if found is not None:
            if not gone:
                if not found:
                    gone = True
                    print("[erase_study] Device gone; waiting for it to come back...", file=log, flush=True)
            elif len(found) > 1:
                raise ReplugError(
                    f"{len(found)} devices matching {info.display_name!r} ({info.size_bytes} bytes) "
                    f"reappeared: {[d.path for d in found]}; refusing to guess."
                )
            elif len(found) == 1:
                print(f"[erase_study] Device back as {found[0].path}.", file=log, flush=True)
                return found[0]
        if clock() >= deadline:
            phase = "reappear" if gone else "disappear"
            raise ReplugError(f"timed out after {timeout_s} s waiting for {info.path} to {phase}")
        sleep(poll_interval_s)


_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def load_ground_truth_manifest(path: Path) -> list[dict]:
    """Load and validate a ground-truth manifest: [{"name","sha256","size","kind"}, ...]."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(data, dict) and "files" in data:
        data = data["files"]
    if not isinstance(data, list) or not data:
        raise ValueError(f"{path}: manifest must be a non-empty JSON list of file entries")
    out = []
    for i, entry in enumerate(data):
        missing = {"name", "sha256", "size", "kind"} - set(entry)
        if missing:
            raise ValueError(f"{path}: entry {i} missing keys {sorted(missing)}")
        sha = str(entry["sha256"]).lower()
        if not _SHA256_RE.match(sha):
            raise ValueError(f"{path}: entry {i} sha256 is not 64 hex chars")
        out.append({"name": entry["name"], "sha256": sha, "size": int(entry["size"]), "kind": entry["kind"]})
    return out


def ground_truth_report(summary, wanted_sha256s: set[str]) -> dict:
    """Which of `wanted_sha256s` each engine recovered (exact SHA-256 match).

    Every engine in `summary.engine_runs` appears with its status, so "ran,
    recovered nothing" and "never ran" stay distinguishable.
    """
    by_engine: dict[str, dict] = {
        r.name: {"status": r.status, "recovered": set()} for r in summary.engine_runs
    }
    for c in summary.candidates:
        if c.sha256 and c.sha256 in wanted_sha256s:
            by_engine.setdefault(c.source_engine, {"status": "ran", "recovered": set()})["recovered"].add(c.sha256)
    any_engine = set().union(*(v["recovered"] for v in by_engine.values())) if by_engine else set()
    return {
        "match_rule": "exact_sha256",
        "expected": len(wanted_sha256s),
        "recovered_any": sorted(any_engine),
        "not_recovered": sorted(wanted_sha256s - any_engine),
        "by_engine": {
            name: {"status": v["status"], "recovered": sorted(v["recovered"]), "count": len(v["recovered"])}
            for name, v in by_engine.items()
        },
    }


def _scan_payload_summary(summary) -> dict:
    return {
        # Same rule as the app: only file-recovery engines decide; bulk_extractor
        # PII features are logged but never make the verdict "data_found".
        "verdict": summary.erase_verdict,
        "check_performed": summary.check_performed,
        "candidates_found": len(summary.candidates),
        "engines_used": summary.engines_used,
        "engines_unavailable": summary.engines_unavailable,
        "engines_crashed": summary.engines_crashed,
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
    ground_truth: Path | None = None,
    replug_timeout_s: float = 600.0,
) -> dict:
    std_id = _STANDARD_ALIASES.get(standard, standard)
    out_dir.mkdir(parents=True, exist_ok=True)
    backend = get_backend()
    target = Path(device_path)
    is_image_target = target.is_file()

    # Step 1: enumerate / resolve info + assert_safe()
    info = disk_image_info(str(target)) if is_image_target else backend.get_device_info(device_path)
    assert_safe(info, backend)

    # Validate --ground-truth before anything is written.
    manifest_files: list[dict] = []
    if ground_truth is not None:
        if plant > 0:
            raise ValueError("use either --plant or --ground-truth, not both")
        manifest_files = load_ground_truth_manifest(ground_truth)
    manifest_hashes = {m["sha256"] for m in manifest_files}

    # Step 2: plant ground truth (disk-image targets only; real USB sticks must
    # be populated/unmounted by the operator or mounted volume before run)
    planted_files: list[dict] = []
    if plant > 0:
        if not is_image_target:
            raise RuntimeError(
                "--plant is supported directly on disk image targets; for physical USB "
                "sticks, copy files onto the stick (scripts/tools/make_ground_truth_set.py), "
                "eject it cleanly, and pass --ground-truth MANIFEST.json instead."
            )
        planted_files = _plant_on_image(target, plant)
        info = disk_image_info(str(target))

    planted_deleted_hashes = {p["sha256"] for p in planted_files if p.get("deleted")}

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
            recovered_hashes = set(before_scan_info["candidate_sha256s"])
            before_scan_info["planted_deleted_recovered"] = sorted(planted_deleted_hashes & recovered_hashes)
            before_scan_info["planted_deleted_by_engine"] = ground_truth_report(before_summary, planted_deleted_hashes)
        if manifest_files:
            before_scan_info["ground_truth"] = ground_truth_report(before_summary, manifest_hashes)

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
        path_before_replug = info.path
        replug_waited_s: float | None = None
        if not is_image_target and replug_prompt:
            t0 = time.monotonic()
            info = wait_for_replug(backend, info, timeout_s=replug_timeout_s)
            replug_waited_s = round(time.monotonic() - t0, 1)
            info = backend.get_device_info(info.path)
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
            # Re-resolved path: the disk number may have changed on replug.
            after_scan_source = info.path if not is_image_target else erase_result.effective_target_path

        # Step 7: recovery scan on after.img
        dev_fp = fingerprint(info)
        target_label = f"{info.display_name} ({dev_fp})"
        after_summary = run_recovery_scan(
            source_path=after_scan_source,
            output_dir=str(out_dir / "scan_after"),
            ledger=ledger,
            target_label=target_label,
        )
        if not no_image:
            after_summary.copy_check = check_copy(after_scan_source, erase_result, info.size_bytes)
        mark_wipe_fill_hits(
            after_summary.candidates, after_scan_source, erase_result, info.size_bytes,
            every_byte_matched=every_byte_matched(after_summary, erase_result),
        )
        after_scan_info = _scan_payload_summary(after_summary)
        after_scan_info["verdict"] = resolve_post_erase_verdict(after_summary, erase_result)
        if planted_files:
            after_scan_info["planted_deleted_by_engine"] = ground_truth_report(after_summary, planted_deleted_hashes)
        if manifest_files:
            after_scan_info["ground_truth"] = ground_truth_report(after_summary, manifest_hashes)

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
                "engines_crashed": after_scan_info["engines_crashed"],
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
                "path_before_replug": path_before_replug,
                "path_after_replug": info.path,
                "replugged": replug_waited_s is not None,
                "replug_waited_s": replug_waited_s,
            },
            "standard": std_id,
            "full_verify": full_verify,
            "imaged": not no_image,
            "before_image_sha256": before_sha,
            "after_image_sha256": after_sha,
            "planted_files": planted_files,
            "ground_truth_manifest": (
                {
                    "path": str(ground_truth),
                    "sha256": hashlib.sha256(Path(ground_truth).read_bytes()).hexdigest(),
                    "files": manifest_files,
                }
                if ground_truth is not None
                else None
            ),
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
    parser.add_argument("--plant", type=int, default=0, help="Disk-image targets only: any N>0 REPLACES the image with a FAT16 fixture holding exactly two .txt ground-truth files (one deleted, one kept); N is recorded, not a file count. For mixed file types use --ground-truth")
    parser.add_argument("--ground-truth", type=Path, default=None, help="Manifest JSON of files copied onto the stick before the run (from make_ground_truth_set.py)")
    parser.add_argument("--no-replug-prompt", action="store_true", help="Do not wait for a physical unplug/replug")
    parser.add_argument("--replug-timeout", type=float, default=600.0, help="Seconds to wait for the unplug + replug (default 600)")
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
        ground_truth=args.ground_truth,
        replug_timeout_s=args.replug_timeout,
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
