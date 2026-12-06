"""Tests for M8: image-before-scan verification and scripts/experiments/erase_study.py."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.core.audit.ledger import AuditLedger
from app.core.devices.enumerator import disk_image_info, get_backend
from app.core.erasure.post_erase_verification import run_verified_drive_erase
from app.core.recovery.photorec_engine import PhotoRecEngine
from app.core.recovery.tsk_engine import TskEngine
from scripts.experiments.erase_study import run_study
from tests.fixtures.fat_image import make_fat16_image_with_deleted_file


def test_verified_erase_with_image_before_scan_records_sha256(tmp_path: Path) -> None:
    image_path = tmp_path / "target.img"
    make_fat16_image_with_deleted_file(str(image_path))
    info = disk_image_info(str(image_path))
    backend = get_backend()
    ledger = AuditLedger(tmp_path / "audit.sqlite3", hmac_key=b"test-only-fixed-key")

    try:
        result = run_verified_drive_erase(
            info=info,
            backend=backend,
            standard_id="single_pass_zero",
            ledger=ledger,
            simulation_mode=False,
            user_confirmed=True,
            image_before_scan=True,
            image_dir=tmp_path / "imaged",
            keep_image=True,
        )
        assert result.erase.ok
        assert result.scanned_image_path is not None
        assert Path(result.scanned_image_path).is_file()
        assert result.scanned_image_sha256 and len(result.scanned_image_sha256) == 64

        pev = [e for e in ledger.get_entries() if e.action == "post_erase_verification"][0]
        assert pev.payload["scanned_image_sha256"] == result.scanned_image_sha256
        assert pev.payload["scanned_image_path"] == result.scanned_image_path
        assert pev.payload["scan_source"] == "image"
        assert pev.payload["scanned_image_deleted"] is False
    finally:
        ledger.close()


def test_erase_study_end_to_end_on_disk_image(tmp_path: Path) -> None:
    if not TskEngine().is_available():
        pytest.skip("pytsk3 is not installed")

    target_img = tmp_path / "study_target.img"
    target_img.write_bytes(b"\x00" * (16 * 1024 * 1024))
    out_dir = tmp_path / "study_out"

    # Fixed random-pass seed verified clean under PhotoRec + bulk_extractor so
    # this end-to-end pipeline test does not flake on chance signature collisions
    # in fresh random keystreams (see docs/evaluation.md).
    fixed_seed = b"vera-experiment-wipe-seed-0001"
    run_data = run_study(
        device_path=str(target_img),
        standard="dod",
        out_dir=out_dir,
        full_verify=True,
        no_image=False,
        plant=1,
        replug_prompt=False,
        hermetic=True,
        random_seed=fixed_seed,
    )

    assert run_data["erase"]["ok"] is True
    assert [p["verification_mode"] for p in run_data["erase"]["passes"]] == ["constant", "constant", "exact"]
    assert run_data["erase"]["passes"][2]["seed_hex"] == fixed_seed.hex()
    assert run_data["before_scan"]["check_performed"] is True
    assert run_data["before_scan"]["candidates_found"] >= 1
    assert len(run_data["before_scan"]["planted_deleted_recovered"]) >= 1
    by_engine = run_data["before_scan"]["planted_deleted_by_engine"]["by_engine"]
    assert by_engine["pytsk3"]["count"] >= 1
    assert run_data["after_scan"]["planted_deleted_by_engine"]["recovered_any"] == []
    assert run_data["device"]["path_before_replug"] == run_data["device"]["path_after_replug"]
    assert run_data["device"]["replugged"] is False

    expected_verdict = "clean" if PhotoRecEngine().is_available() else "incomplete"
    assert run_data["after_scan"]["check_performed"] is True
    assert run_data["after_scan"]["verdict"] == expected_verdict
    assert run_data["after_scan"]["candidates_found"] == 0
    if not PhotoRecEngine().is_available():
        assert "photorec" in run_data["after_scan"]["engines_unavailable"]

    assert (out_dir / "before.img").is_file()
    assert (out_dir / "before.img.sha256").is_file()
    assert (out_dir / "after.img").is_file()
    assert (out_dir / "after.img.sha256").is_file()
    assert (out_dir / "certificate.json").is_file()
    assert json.loads((out_dir / "run.json").read_text())["after_scan"]["verdict"] == expected_verdict
