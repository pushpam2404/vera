"""Same 4 GiB image and seed as study/f7_image_*, through the app's wipe + full read-back + scan, at two PhotoRec limits."""
import json, sys
from pathlib import Path
from app.core.audit.ledger import AuditLedger
from app.core.devices.enumerator import disk_image_info, get_backend
from app.core.erasure.post_erase_verification import full_readback_confirmed, run_verified_drive_erase
from app.core.recovery import photorec_engine
from tests.fixtures.negative_controls import DEFAULT_WIPE_SEED
limit = float(sys.argv[1]); out = Path(__file__).parent / f"t{limit:g}"; out.mkdir(exist_ok=True)
img = out / "target.img"
with open(img, "wb") as f: f.truncate(4 * 1024**3)
photorec_engine._SCAN_TIMEOUT_SECONDS = limit
led = AuditLedger(out / "audit.sqlite3", hmac_key=b"hw-rerun-hermetic-key")
r = run_verified_drive_erase(disk_image_info(str(img)), get_backend(), "single_pass_random", led, simulation_mode=False,
    user_confirmed=True, verify_fraction=1.0, random_seed=DEFAULT_WIPE_SEED)
rc = r.recovery_check
d = dict(limit_s=limit, verdict=r.verdict, erase_ok=r.erase.ok, full=full_readback_confirmed(r.erase),
    engines=[(e.name, e.status, e.candidates_found, (e.error or "")[-40:]) for e in rc.engine_runs],
    files=[(c.source_engine, c.suggested_name, c.size_bytes) for c in rc.file_candidates])
led.close(); img.unlink(); (out / "result.json").write_text(json.dumps(d, indent=1)); print(json.dumps(d))
