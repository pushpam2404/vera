"""Foreign-ciphertext control through the app's erase + read-back + scan, with a wiper that writes nothing.

Fault injected: write_pass is replaced by a no-op that still reports the algorithm, so the read-back
must fail. Image files only.
"""
import json, tempfile
from pathlib import Path
from unittest.mock import patch
from app.core.audit.ledger import AuditLedger
from app.core.devices.enumerator import disk_image_info, get_backend
from app.core.erasure.keystream import current_algorithm
from app.core.erasure.post_erase_verification import run_verified_drive_erase
from app.core.reporting.report_builder import build_drive_erase_report
from tests.fixtures.negative_controls import DEFAULT_WIPE_SEED, make_encrypted_residue_image

out = []
for mib in (16, 512, 2048):
    with tempfile.TemporaryDirectory() as td:
        fix = make_encrypted_residue_image(f"{td}/c.img", size_bytes=mib * 1024 * 1024)
        info = disk_image_info(fix.image_path)
        ledger = AuditLedger(Path(td) / "a.sqlite3", hmac_key=b"study-only-fixed-key")
        with patch("app.core.erasure.drive_eraser.write_pass", lambda *a, **k: current_algorithm()), \
             patch("app.core.erasure.post_erase_verification.DATA_DIR", Path(td)):
            r = run_verified_drive_erase(info, get_backend(), "single_pass_random", ledger, simulation_mode=False,
                                         user_confirmed=True, verify_fraction=1.0, random_seed=DEFAULT_WIPE_SEED)
        report = build_drive_erase_report(r.erase, info, r.recovery_check)
        out.append({"size_mib": mib, "erase_ok": r.erase.ok, "report_result": report.summary["result"],
                    "scan_only_verdict_old_rule": r.recovery_check.erase_verdict, "verdict": r.verdict,
                    "engines": [[e.name, e.status, e.candidates_found] for e in r.recovery_check.engine_runs],
                    "notice": report.notice})
        ledger.close()
(Path(__file__).parent / "results.json").write_text(json.dumps(out, indent=1))
for c in out:
    print(c["size_mib"], c["report_result"], c["scan_only_verdict_old_rule"], "->", c["verdict"], c["engines"])
