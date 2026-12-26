"""Run the final build (run_verified_drive_erase) on disk images only. Never a device."""
import dataclasses, os, sys, time, json
from pathlib import Path

HERE = Path(__file__).resolve().parent
os.environ.setdefault("APP_DATA_DIR", str(HERE / "run8_data"))  # before any app import

from app.core.audit.ledger import AuditLedger
from app.core.devices.enumerator import disk_image_info, get_backend
from app.core.erasure.post_erase_verification import resolve_post_erase_verdict, run_verified_drive_erase


def run(image: Path, seed: bytes, policy: str | None, ledger_path: Path) -> dict:
    assert image.is_file() and not str(image).startswith("/dev/")
    info = disk_image_info(str(image))
    assert info.is_disk_image
    ledger = AuditLedger(ledger_path, hmac_key=b"run8-study-key")
    t0 = time.monotonic()
    res = run_verified_drive_erase(info, get_backend(), "single_pass_random", ledger, simulation_mode=False,
                                   user_confirmed=True, sampling_policy=policy, random_seed=seed)
    final = res.erase.pass_results[-1]
    scan = res.recovery_check
    hits = [{"name": c.suggested_name, "size": c.size_bytes, "runs": c.engine_metadata.get("byte_runs"),
             "fill_check": c.fill_check} for c in scan.candidates if c.source_engine == "photorec"]
    fill_checks = [c.fill_check for c in scan.candidates]
    for c in scan.candidates:  # the verdict the same run would give without the re-check
        c.fill_check = None
    before = resolve_post_erase_verdict(scan, res.erase)
    for c, f in zip(scan.candidates, fill_checks):
        c.fill_check = f
    # the verdict a full read-back of the same known fill would give (derived, not run)
    as_full = dataclasses.replace(final, coverage_upper_bound=0.0, samples_checked=final.total_blocks)
    full = resolve_post_erase_verdict(scan, dataclasses.replace(res.erase, pass_results=[*res.erase.pass_results[:-1], as_full]))
    return {
        "verdict_full_derived": full, "verdict": res.verdict, "verdict_without_recheck": before, "readback_ok": res.erase.ok,
        "blocks_read": final.samples_checked, "blocks_total": final.total_blocks, "offsets_checked": final.offsets_checked,
        "engines": {r.name: [r.status, r.candidates_found] for r in scan.engine_runs},
        "photorec_hits": hits, "other_file_hits": [[c.source_engine, c.suggested_name] for c in scan.file_candidates if c.source_engine != "photorec"],
        "seconds": round(time.monotonic() - t0, 1),
    }
