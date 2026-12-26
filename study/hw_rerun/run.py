"""One hardware re-run of the GUI path (F6 + F7 code) on the junk USB stick.

single_pass_random + full exact verify, image the stick before the recovery
scan (image_before_scan=True, as the GUI does), all four engines.
"""
import json, sys, time
from pathlib import Path
from app.core.audit.ledger import AuditLedger
from app.core.devices.enumerator import get_backend
from app.core.devices.safety import assert_safe
from app.core.erasure.post_erase_verification import full_readback_confirmed, run_verified_drive_erase

DEV, NAME, SIZE = "/dev/disk4", "USB DISK 2.0", 7_751_073_792
out = Path(__file__).parent
backend = get_backend()
info = backend.get_device_info(DEV)
print("target:", info.display_name, info.size_bytes, info.is_removable if hasattr(info, "is_removable") else "", flush=True)
if info.size_bytes != SIZE or NAME not in (info.display_name or ""):
    sys.exit(f"refusing: {DEV} is {info.display_name!r} {info.size_bytes} B, not {NAME!r} {SIZE} B")
assert_safe(info, backend)

ledger = AuditLedger(out / "audit.sqlite3", hmac_key=b"hw-rerun-hermetic-key")
last = [0.0]
def prog(*a):
    msg = " ".join(str(x) for x in a)
    if time.monotonic() - last[0] > 30 or "100" in msg or not msg.startswith(("write", "verify", "imag")):
        print(time.strftime("%H:%M:%S"), msg, flush=True); last[0] = time.monotonic()
t0 = time.monotonic()
res = run_verified_drive_erase(
    info, backend, "single_pass_random", ledger,
    simulation_mode=False, user_confirmed=True, verify_fraction=1.0,
    image_before_scan=True, image_dir=out / "images", keep_image=False, progress_cb=prog,
)
rc = res.recovery_check
summary = {
    "wall_s": round(time.monotonic() - t0, 1),
    "erase_ok": res.erase.ok, "erase_error": res.erase.error,
    "passes": [dict(mode=p.verification_mode, checked=p.samples_checked, total=p.total_blocks,
                    bound=p.coverage_upper_bound, failures=len(p.failures), ok=p.ok) for p in res.erase.pass_results],
    "full_readback_confirmed": full_readback_confirmed(res.erase),
    "verdict": res.verdict, "scan_source": res.scan_source,
    "scanned_image_sha256": res.scanned_image_sha256, "scanned_image_deleted": res.scanned_image_deleted,
    "engine_runs": [dict(name=r.name, status=r.status, found=r.candidates_found, error=r.error) for r in (rc.engine_runs if rc else [])],
    "file_candidates": [dict(engine=c.source_engine, name=c.suggested_name, size=c.size_bytes) for c in (rc.file_candidates if rc else [])],
    "chain_ok": ledger.verify_chain().ok if hasattr(ledger.verify_chain(), "ok") else str(ledger.verify_chain()),
}
ledger.close()
(out / "result.json").write_text(json.dumps(summary, indent=1))
print(json.dumps(summary, indent=1), flush=True)
