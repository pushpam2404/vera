"""Second hardware round: forced PhotoRec timeout (F7), and the H3 + H6 workflow on another drive.

Needs root for a real drive (sudo). Never runs against a drive assert_safe() refuses.

    # F7, read-only: PhotoRec is killed after a few seconds; expect "incomplete"
    sudo .venv/bin/python -m scripts.experiments.hardware_rerun scan --device /dev/diskN --photorec-timeout 5 --out-dir study/f7_stick

    # H3 + H6, ERASES THE DRIVE: random wipe, full read-back, image if space allows, four-engine scan
    sudo .venv/bin/python -m scripts.experiments.hardware_rerun wipe --device /dev/diskN --out-dir study/ssd_run
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from pathlib import Path

from app.core.audit.ledger import AuditLedger
from app.core.devices.enumerator import disk_image_info, get_backend
from app.core.devices.safety import assert_safe
from app.core.erasure.post_erase_verification import full_readback_confirmed, run_verified_drive_erase
from app.core.recovery import photorec_engine
from app.core.recovery.photorec_engine import PhotoRecEngine
from app.core.recovery.png_gap_engine import PngGapEngine
from app.core.recovery.scan_service import ScanSummary, run_recovery_scan
from app.core.recovery.tsk_engine import TskEngine

_HERMETIC_KEY = b"hw-rerun-hermetic-key"
_IMAGE_HEADROOM = 512 * 1024 * 1024


def _progress(*parts) -> None:
    now = time.monotonic()
    msg = " ".join(str(p) for p in parts)
    if now - _progress.last > 30 or not msg.startswith(("write", "verify", "imag")):
        print(time.strftime("%H:%M:%S"), msg, flush=True)
        _progress.last = now


_progress.last = 0.0


def _scan_summary(scan: ScanSummary) -> dict:
    return {
        "engine_runs": [
            {"name": r.name, "status": r.status, "found": r.candidates_found, "error": r.error}
            for r in scan.engine_runs
        ],
        "file_candidates": [
            {"engine": c.source_engine, "name": c.suggested_name, "size": c.size_bytes}
            for c in scan.file_candidates
        ],
    }


def scan_only(info, out_dir: Path, ledger: AuditLedger) -> dict:
    # bulk_extractor never affects the verdict and is the slowest engine, so it is left out.
    engines = [TskEngine(), PhotoRecEngine(), PngGapEngine()]
    scan = run_recovery_scan(info.path, str(out_dir / "scan"), ledger, engines=engines, progress_cb=_progress)
    return {"verdict": scan.erase_verdict, **_scan_summary(scan)}


def wipe(info, backend, out_dir: Path, ledger: AuditLedger) -> dict:
    image = shutil.disk_usage(out_dir).free >= info.size_bytes + _IMAGE_HEADROOM
    res = run_verified_drive_erase(
        info, backend, "single_pass_random", ledger,
        simulation_mode=False, user_confirmed=True, verify_fraction=1.0,
        image_before_scan=image, image_dir=out_dir / "images", keep_image=False, progress_cb=_progress,
    )
    return {
        "verdict": res.verdict,
        "erase_ok": res.erase.ok,
        "erase_error": res.erase.error,
        "passes": [
            {"mode": p.verification_mode, "checked": p.samples_checked, "total": p.total_blocks,
             "failures": len(p.failures), "seed_hex": p.seed_hex}
            for p in res.erase.pass_results
        ],
        "full_readback_confirmed": full_readback_confirmed(res.erase),
        "scan_source": res.scan_source,
        **(_scan_summary(res.recovery_check) if res.recovery_check else {}),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("mode", choices=("scan", "wipe"))
    parser.add_argument("--device", required=True)
    parser.add_argument("--out-dir", required=True, type=Path)
    parser.add_argument("--photorec-timeout", type=float, help="seconds before PhotoRec is killed (default 600)")
    args = parser.parse_args(argv)

    backend = get_backend()
    info = disk_image_info(args.device) if Path(args.device).is_file() else backend.get_device_info(args.device)
    assert_safe(info, backend)
    print(f"target: {info.path}  {info.display_name}  {info.size_bytes:,} bytes")
    if args.mode == "wipe":
        typed = input(f"This ERASES the drive above. Type its size in bytes ({info.size_bytes}) to continue: ")
        if typed.replace(",", "").strip() != str(info.size_bytes):
            sys.exit("Size did not match; nothing was written.")

    if args.photorec_timeout is not None:
        photorec_engine._SCAN_TIMEOUT_SECONDS = args.photorec_timeout
    args.out_dir.mkdir(parents=True, exist_ok=True)
    ledger = AuditLedger(args.out_dir / "audit.sqlite3", hmac_key=_HERMETIC_KEY)
    started = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    t0 = time.monotonic()
    try:
        outcome = (
            scan_only(info, args.out_dir, ledger)
            if args.mode == "scan"
            else wipe(info, backend, args.out_dir, ledger)
        )
        result = {
            "mode": args.mode,
            "device": {"name": info.display_name, "model": info.model, "size_bytes": info.size_bytes,
                       "topology": info.topology_type},
            "started": started,
            "wall_s": round(time.monotonic() - t0, 1),
            "photorec_timeout_s": photorec_engine._SCAN_TIMEOUT_SECONDS,
            **outcome,
            "chain_ok": ledger.verify_chain().ok,
        }
    finally:
        ledger.close()
    (args.out_dir / "result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
