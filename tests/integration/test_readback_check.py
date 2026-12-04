"""readback_check.py (test-plan H4) against an image wiped by run_drive_erase."""
from __future__ import annotations

import json
from pathlib import Path

from app.core.audit.ledger import AuditLedger
from app.core.devices.enumerator import disk_image_info, get_backend
from app.core.erasure.drive_eraser import run_drive_erase
from scripts.experiments.readback_check import compare_buffered, keystream_readback, main

SIZE = 2 * 1024 * 1024 + 4096  # not a multiple of the chunk size


def _wiped_image(tmp_path: Path) -> tuple[Path, str, str]:
    img = tmp_path / "t.img"
    img.write_bytes(b"\xaa" * SIZE)
    ledger = AuditLedger(tmp_path / "a.sqlite3", hmac_key=b"test-only-fixed-key")
    try:
        res = run_drive_erase(
            disk_image_info(str(img)), get_backend(), "single_pass_random", ledger,
            simulation_mode=False, user_confirmed=True, random_seed=b"readback-test-seed",
        )
    finally:
        ledger.close()
    assert res.ok
    last = res.pass_results[-1]
    return img, last.seed_hex, last.keystream_algorithm


def test_readback_matches_then_detects_single_corrupt_byte(tmp_path: Path) -> None:
    img, seed_hex, algo = _wiped_image(tmp_path)
    ok = keystream_readback(str(img), bytes.fromhex(seed_hex), algo, SIZE, chunk_size=1024 * 1024)
    assert ok["match"] and ok["bytes_compared"] == SIZE and ok["mismatching_bytes"] == 0
    assert ok["first_mismatch_offset"] is None

    bad_off = 1_500_123
    with open(img, "r+b") as f:
        f.seek(bad_off)
        b = f.read(1)
        f.seek(bad_off)
        f.write(bytes([b[0] ^ 0xFF]))
    out = tmp_path / "rb.json"
    rc = main(["--device", str(img), "--seed-hex", seed_hex, "--algorithm", algo,
               "--size", str(SIZE), "--json-out", str(out)])
    res = json.loads(out.read_text())
    assert rc == 1 and not res["match"]
    assert res["mismatching_bytes"] == 1 and res["first_mismatch_offset"] == bad_off


def test_compare_buffered_reports_difference(tmp_path: Path) -> None:
    a, b = tmp_path / "a.bin", tmp_path / "b.bin"
    a.write_bytes(b"\x00" * 1024 * 1024)
    b.write_bytes(b"\x00" * 1024 * 1024)
    assert compare_buffered(str(a), str(b), 1024 * 1024)["differ"] is False
    b.write_bytes(b"\x00" * 4096 + b"\x01" + b"\x00" * (1024 * 1024 - 4097))
    r = compare_buffered(str(a), str(b), 1024 * 1024)
    assert r["differ"] and r["first_mismatch_offset"] == 4096 and r["mismatching_bytes"] == 1
