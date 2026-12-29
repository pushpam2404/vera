"""Run the frozen build on disk images only. Never a device. Run every script from a checkout of commit d341fd3 (v1.3)."""
import json, os, sys, tempfile, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, os.getcwd())
WORK = Path(tempfile.mkdtemp(prefix="final_build_", dir=HERE))
os.environ["APP_DATA_DIR"] = str(WORK / "data")

import app.core.recovery.scan_service as scan_service  # noqa: E402
from app.core.audit.ledger import AuditLedger  # noqa: E402
from app.core.devices.enumerator import disk_image_info, get_backend  # noqa: E402
from app.core.erasure.post_erase_verification import run_verified_drive_erase  # noqa: E402

real_engines = scan_service._default_engines
scan_service._default_engines = lambda: [e for e in real_engines() if e.name != "bulk_extractor"]
MODES = {"S": {}, "C": {"image_before_scan": True}, "F": {"sampling_policy": "full"}}


def run(image: Path, mode: str, seed: bytes | None = None, standard: str = "single_pass_random") -> dict:
    assert image.is_file() and not str(image).startswith("/dev/")
    ledger = AuditLedger(WORK / "audit.sqlite3", hmac_key=b"final-build-study-key")
    t0 = time.monotonic()
    r = run_verified_drive_erase(disk_image_info(str(image)), get_backend(), standard, ledger, simulation_mode=False,
                                 user_confirmed=True, random_seed=seed, image_dir=WORK / "copy", **MODES[mode])
    ledger.close()
    final, scan = r.erase.pass_results[-1], r.recovery_check
    copy = scan.copy_check
    return {
        "verdict": r.verdict, "readback_ok": r.erase.ok, "blocks_read": final.samples_checked, "blocks_total": final.total_blocks,
        "copy_ok": None if copy is None else copy.ok, "copy_blocks": None if copy is None else copy.samples_checked,
        "offsets_checked": final.offsets_checked if final.samples_checked < final.total_blocks else "all",
        "engines": {e.name: [e.status, e.candidates_found] for e in scan.engine_runs},
        "hits": [[c.source_engine, c.suggested_name, c.size_bytes, c.fill_check] for c in scan.candidates],
        "seconds": round(time.monotonic() - t0, 1),
    }


class Results:
    def __init__(self, name: str):
        self.path = HERE / f"{name}.json"
        self.rows = json.loads(self.path.read_text()) if self.path.exists() else {}

    def add(self, key: str, make) -> None:
        if key in self.rows:
            return
        self.rows[key] = row = make()
        self.path.write_text(json.dumps(self.rows, indent=1))
        print(key, row["verdict"], [h[3] for h in row["hits"]], row["seconds"], flush=True)
