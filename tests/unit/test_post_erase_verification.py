from __future__ import annotations

from pathlib import Path

import pytest
from unittest.mock import MagicMock, patch

from app.core.audit.ledger import AuditLedger
from app.core.devices.enumerator import disk_image_info, get_backend
from app.core.erasure.drive_eraser import DriveEraseResult
from app.core.erasure.post_erase_verification import VerifiedDriveEraseResult, run_verified_drive_erase
from tests.fixtures.fat_image import make_fat16_image_with_deleted_file


def test_post_erase_verification_simulation_mode(tmp_path: Path) -> None:
    ledger_db = tmp_path / "audit.sqlite3"
    ledger = AuditLedger(ledger_db, hmac_key=b"test-only-fixed-key")
    
    fake_img = tmp_path / "fake_image.img"
    fake_img.write_bytes(b"0" * 1024)
    info = disk_image_info(str(fake_img))
    backend = get_backend()
    
    with patch("app.core.erasure.post_erase_verification.run_drive_erase") as mock_erase:
        mock_erase.return_value = DriveEraseResult(
            ok=True,
            standard_id="single_pass_zero",
            simulation_mode=True,
            device_fingerprint="fake-fingerprint",
            pass_results=[],
            error=None,
            effective_target_path=str(fake_img)
        )
        with patch("app.core.erasure.post_erase_verification.run_recovery_scan") as mock_scan:
            result = run_verified_drive_erase(
                info=info,
                backend=backend,
                standard_id="single_pass_zero",
                ledger=ledger,
                simulation_mode=True,
                user_confirmed=True
            )
            
            # Should NOT call recovery scan if simulation_mode is True
            mock_scan.assert_not_called()
            assert result.recovery_check is None
            assert result.recovery_candidates_found == 0


def test_post_erase_verification_real_run(tmp_path: Path) -> None:
    # Build a real FAT image to test actual erase and recovery scan integration
    image_path = tmp_path / "real_test.img"
    make_fat16_image_with_deleted_file(str(image_path))
    
    ledger_db = tmp_path / "audit.sqlite3"
    ledger = AuditLedger(ledger_db, hmac_key=b"test-only-fixed-key")
    
    info = disk_image_info(str(image_path))
    backend = get_backend()
    
    # Run the verified erase end-to-end, simulation_mode=False
    # This will overwrite the file and then scan it.
    result = run_verified_drive_erase(
        info=info,
        backend=backend,
        standard_id="single_pass_zero",
        ledger=ledger,
        simulation_mode=False,
        user_confirmed=True
    )
    
    # Erase should succeed
    assert result.erase.ok is True
    
    # Recovery check should run and find 0 files since it's zero-filled
    assert result.recovery_check is not None
    assert result.recovery_candidates_found == 0
    assert len(result.recovery_check.candidates) == 0
    
    # Check ledger entries
    entries = ledger.get_entries()
    # Should have a drive_erase, a recovery_scan (logged by run_recovery_scan), and a post_erase_verification
    erase_entries = [e for e in entries if e.action == "drive_erase"]
    assert len(erase_entries) == 1
    erase_entry = erase_entries[0]
    
    pev_entries = [e for e in entries if e.action == "post_erase_verification"]
    assert len(pev_entries) == 1
    pev_entry = pev_entries[0]
    
    # The target strings must match
    assert pev_entry.target == erase_entry.target
    
    # The payload must link back to the erase entry
    assert pev_entry.payload["erase_entry_id"] == erase_entry.entry_id
    assert pev_entry.payload["candidates_found"] == 0
    assert pev_entry.payload["check_performed"] == result.check_performed
    assert pev_entry.payload["verdict"] == result.verdict


def test_crashed_engines_do_not_read_as_a_clean_drive(tmp_path: Path) -> None:
    from app.core.recovery.engine_base import RecoveryEngine
    from app.core.recovery.scan_service import run_recovery_scan

    class ExplodingEngine(RecoveryEngine):
        name = "exploding"

        def is_available(self) -> bool:
            return True

        def scan(self, source_path: str, output_dir: str):
            raise RuntimeError("boom")

    ledger = AuditLedger(tmp_path / "a.sqlite3", hmac_key=b"test-only-fixed-key")
    summary = run_recovery_scan(
        source_path=str(tmp_path / "nonexistent.img"),
        output_dir=str(tmp_path / "out"),
        ledger=ledger,
        engines=[ExplodingEngine()],
    )
    ledger.close()

    assert not summary.check_performed
    assert summary.engines_used == []
    assert summary.engine_runs[0].status == "crashed"
    assert summary.engine_runs[0].error == "boom"


def test_verified_erase_returns_not_performed_when_all_engines_crash(tmp_path: Path) -> None:
    from app.core.recovery.scan_service import EngineRun, ScanSummary

    image_path = tmp_path / "target.img"
    image_path.write_bytes(b"\xAA" * (512 * 1024))
    info = disk_image_info(str(image_path))
    backend = get_backend()
    ledger = AuditLedger(tmp_path / "audit.sqlite3", hmac_key=b"test-only-fixed-key")

    crashed_summary = ScanSummary(
        source_path=str(image_path),
        candidates=[],
        engines_used=[],
        engines_unavailable=[],
        engine_runs=[EngineRun(name="tsk", status="crashed", candidates_found=0, error="crash")],
    )
    with patch("app.core.erasure.post_erase_verification.run_recovery_scan", return_value=crashed_summary):
        result = run_verified_drive_erase(
            info=info,
            backend=backend,
            standard_id="single_pass_zero",
            ledger=ledger,
            simulation_mode=False,
            user_confirmed=True,
        )

    assert result.erase.ok is True
    assert result.check_performed is False
    assert result.verdict == "not_performed"
    pev = [e for e in ledger.get_entries() if e.action == "post_erase_verification"][0]
    assert pev.payload["verdict"] == "not_performed"
    assert pev.payload["check_performed"] is False
    ledger.close()


@pytest.mark.parametrize(
    "runs, expected_verdict",
    [
        # bulk_extractor regex hits alone on a random-fill wipe must not flip a clean file scan.
        ([("pytsk3", "ran"), ("bulk_extractor", "ran")], "clean"),
        # bulk_extractor alone is not a file-recovery check.
        ([("pytsk3", "crashed"), ("bulk_extractor", "ran")], "not_performed"),
    ],
)
def test_bulk_extractor_hits_do_not_decide_the_verdict(tmp_path: Path, runs, expected_verdict) -> None:
    from app.core.recovery.engine_base import RecoveredFileCandidate
    from app.core.recovery.scan_service import EngineRun, ScanSummary

    image_path = tmp_path / "target.img"
    image_path.write_bytes(b"\xAA" * (512 * 1024))
    info = disk_image_info(str(image_path))
    ledger = AuditLedger(tmp_path / "audit.sqlite3", hmac_key=b"test-only-fixed-key")
    be_hit = RecoveredFileCandidate("bulk_extractor", str(tmp_path / "email.txt"), "email.txt", 42)
    summary = ScanSummary(
        source_path=str(image_path),
        candidates=[be_hit],
        engines_used=[n for n, s in runs if s == "ran"],
        engines_unavailable=[],
        engine_runs=[EngineRun(n, s, 1 if n == "bulk_extractor" else 0) for n, s in runs],
    )
    with patch("app.core.erasure.post_erase_verification.run_recovery_scan", return_value=summary):
        result = run_verified_drive_erase(
            info=info, backend=get_backend(), standard_id="single_pass_zero", ledger=ledger,
            simulation_mode=False, user_confirmed=True,
        )

    assert result.verdict == expected_verdict
    pev = [e for e in ledger.get_entries() if e.action == "post_erase_verification"][0]
    assert pev.payload["verdict"] == expected_verdict
    assert pev.payload["pii_artifacts_found"] == 1
    ledger.close()


def test_recovery_scan_positive_control(tmp_path: Path) -> None:
    """The post-erase check must be able to find data when data is present."""
    import pytest
    from app.core.recovery.scan_service import run_recovery_scan
    from app.core.recovery.tsk_engine import TskEngine

    if not TskEngine().is_available():
        pytest.skip("pytsk3 is not installed")

    image = tmp_path / "control.img"
    fixture = make_fat16_image_with_deleted_file(str(image))
    known_sha = fixture.deleted_file_sha256

    ledger = AuditLedger(tmp_path / "audit.sqlite3", hmac_key=b"test-only-fixed-key")
    summary = run_recovery_scan(
        source_path=str(image),
        output_dir=str(tmp_path / "out"),
        ledger=ledger,
    )
    ledger.close()

    assert summary.check_performed
    tsk = [r for r in summary.engine_runs if r.name == "pytsk3"]
    assert tsk and tsk[0].status == "ran" and tsk[0].candidates_found >= 1
    assert any(c.sha256 == known_sha for c in summary.candidates)


def test_sequential_erases_link_to_distinct_erase_entries(tmp_path: Path) -> None:
    image_path = tmp_path / "seq_target.img"
    make_fat16_image_with_deleted_file(str(image_path))
    info = disk_image_info(str(image_path))
    backend = get_backend()
    ledger = AuditLedger(tmp_path / "audit.sqlite3", hmac_key=b"test-only-fixed-key")

    try:
        r1 = run_verified_drive_erase(
            info=info,
            backend=backend,
            standard_id="single_pass_zero",
            ledger=ledger,
            simulation_mode=False,
            user_confirmed=True,
        )
        r2 = run_verified_drive_erase(
            info=info,
            backend=backend,
            standard_id="single_pass_zero",
            ledger=ledger,
            simulation_mode=False,
            user_confirmed=True,
        )

        assert r1.erase.audit_entry_id is not None
        assert r2.erase.audit_entry_id is not None
        assert r1.erase.audit_entry_id != r2.erase.audit_entry_id

        entries = ledger.get_entries()
        erase_entries = [e for e in entries if e.action == "drive_erase"]
        pev_entries = [e for e in entries if e.action == "post_erase_verification"]
        assert len(erase_entries) == 2
        assert len(pev_entries) == 2
        assert erase_entries[0].target == erase_entries[1].target
        assert pev_entries[0].payload["erase_entry_id"] == erase_entries[0].entry_id
        assert pev_entries[1].payload["erase_entry_id"] == erase_entries[1].entry_id
    finally:
        ledger.close()


def test_missing_audit_entry_id_is_not_guessed_from_target_string(tmp_path: Path) -> None:
    from app.core.devices.fingerprint import fingerprint
    from app.core.recovery.scan_service import EngineRun, ScanSummary

    image_path = tmp_path / "missing_id.img"
    image_path.write_bytes(b"\x00" * (256 * 1024))
    info = disk_image_info(str(image_path))
    backend = get_backend()
    ledger = AuditLedger(tmp_path / "audit.sqlite3", hmac_key=b"test-only-fixed-key")

    try:
        target_label = f"{info.display_name} ({fingerprint(info)})"
        prior = ledger.append_entry("drive_erase", target_label, {"standard": "single_pass_zero", "result": "PASS"})
        assert prior.entry_id is not None

        fake_erase = DriveEraseResult(
            ok=True,
            device_fingerprint=fingerprint(info),
            standard_id="single_pass_zero",
            simulation_mode=False,
            effective_target_path=str(image_path),
            audit_entry_id=None,
        )
        clean_summary = ScanSummary(
            source_path=str(image_path),
            candidates=[],
            engines_used=["pytsk3"],
            engines_unavailable=[],
            engine_runs=[EngineRun(name="pytsk3", status="ran", candidates_found=0)],
        )
        with (
            patch("app.core.erasure.post_erase_verification.run_drive_erase", return_value=fake_erase),
            patch("app.core.erasure.post_erase_verification.run_recovery_scan", return_value=clean_summary),
        ):
            run_verified_drive_erase(
                info=info,
                backend=backend,
                standard_id="single_pass_zero",
                ledger=ledger,
                simulation_mode=False,
                user_confirmed=True,
            )

        pev = [e for e in ledger.get_entries() if e.action == "post_erase_verification"][0]
        assert pev.payload["erase_entry_id"] is None
        assert pev.payload["erase_entry_link_status"] == "missing"
    finally:
        ledger.close()
