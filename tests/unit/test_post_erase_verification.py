from __future__ import annotations

import os
import threading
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


def test_verdict_incomplete_when_file_engine_crashes_with_zero_candidates(tmp_path: Path) -> None:
    from app.core.recovery.scan_service import EngineRun, ScanSummary

    image_path = tmp_path / "incomplete.img"
    image_path.write_bytes(b"\x00" * (256 * 1024))
    info = disk_image_info(str(image_path))
    ledger = AuditLedger(tmp_path / "audit.sqlite3", hmac_key=b"test-only-fixed-key")

    try:
        summary = ScanSummary(
            source_path=str(image_path),
            candidates=[],
            engines_used=["pytsk3", "png_gap_carver"],
            engines_unavailable=[],
            engine_runs=[
                EngineRun("pytsk3", "ran", 0),
                EngineRun("photorec", "crashed", 0, "timed out"),
                EngineRun("png_gap_carver", "ran", 0),
            ],
        )
        assert summary.erase_verdict == "incomplete"

        with patch("app.core.erasure.post_erase_verification.run_recovery_scan", return_value=summary):
            result = run_verified_drive_erase(
                info=info,
                backend=get_backend(),
                standard_id="single_pass_zero",
                ledger=ledger,
                simulation_mode=False,
                user_confirmed=True,
            )

        assert result.verdict == "incomplete"
        pev = [e for e in ledger.get_entries() if e.action == "post_erase_verification"][0]
        assert pev.payload["verdict"] == "incomplete"
        assert pev.payload["engines_crashed"] == ["photorec"]
    finally:
        ledger.close()


def test_verdict_incomplete_when_file_engine_unavailable_with_zero_candidates(tmp_path: Path) -> None:
    from app.core.recovery.scan_service import EngineRun, ScanSummary
    from app.core.reporting.report_builder import build_drive_erase_report

    image_path = tmp_path / "incomplete_unavail.img"
    image_path.write_bytes(b"\x00" * (256 * 1024))
    info = disk_image_info(str(image_path))
    ledger = AuditLedger(tmp_path / "audit.sqlite3", hmac_key=b"test-only-fixed-key")

    try:
        summary = ScanSummary(
            source_path=str(image_path),
            candidates=[],
            engines_used=["pytsk3", "png_gap_carver"],
            engines_unavailable=["photorec"],
            engine_runs=[
                EngineRun("pytsk3", "ran", 0),
                EngineRun("photorec", "unavailable", 0),
                EngineRun("png_gap_carver", "ran", 0),
            ],
        )
        assert summary.erase_verdict == "incomplete"
        assert summary.file_engines_unavailable == ["photorec"]

        with patch("app.core.erasure.post_erase_verification.run_recovery_scan", return_value=summary):
            result = run_verified_drive_erase(
                info=info,
                backend=get_backend(),
                standard_id="single_pass_zero",
                ledger=ledger,
                simulation_mode=False,
                user_confirmed=True,
            )

        assert result.verdict == "incomplete"
        pev = [e for e in ledger.get_entries() if e.action == "post_erase_verification"][0]
        assert pev.payload["verdict"] == "incomplete"
        assert pev.payload["engines_unavailable"] == ["photorec"]

        report = build_drive_erase_report(result.erase, info, summary)
        assert report.summary["post_erase_verification"]["verdict"] == "incomplete"
        assert report.summary["post_erase_verification"]["engines_unavailable"] == ["photorec"]
        assert "INCOMPLETE" in (report.notice or "")
        assert "photorec not installed" in (report.notice or "")
    finally:
        ledger.close()


def test_verdict_clean_when_only_bulk_extractor_unavailable(tmp_path: Path) -> None:
    from app.core.recovery.scan_service import EngineRun, ScanSummary

    summary = ScanSummary(
        source_path=str(tmp_path / "clean_no_be.img"),
        candidates=[],
        engines_used=["pytsk3", "photorec", "png_gap_carver"],
        engines_unavailable=["bulk_extractor"],
        engine_runs=[
            EngineRun("pytsk3", "ran", 0),
            EngineRun("photorec", "ran", 0),
            EngineRun("png_gap_carver", "ran", 0),
            EngineRun("bulk_extractor", "unavailable", 0),
        ],
    )
    assert summary.file_engines_unavailable == []
    assert summary.engines_unavailable == ["bulk_extractor"]
    assert summary.erase_verdict == "clean"


def test_verdict_data_found_wins_over_unavailable_engine(tmp_path: Path) -> None:
    from app.core.recovery.engine_base import RecoveredFileCandidate
    from app.core.recovery.scan_service import EngineRun, ScanSummary

    cand = RecoveredFileCandidate("pytsk3", str(tmp_path / "secret.txt"), "secret.txt", 128)
    summary = ScanSummary(
        source_path=str(tmp_path / "dirty_unavail.img"),
        candidates=[cand],
        engines_used=["pytsk3", "png_gap_carver"],
        engines_unavailable=["photorec"],
        engine_runs=[
            EngineRun("pytsk3", "ran", 1),
            EngineRun("photorec", "unavailable", 0),
            EngineRun("png_gap_carver", "ran", 0),
        ],
    )
    assert summary.erase_verdict == "data_found"


@pytest.mark.parametrize("bulk_status", ["unavailable", "ran"])
def test_verdict_not_performed_when_all_file_engines_unavailable(
    tmp_path: Path, bulk_status: str
) -> None:
    from app.core.recovery.scan_service import EngineRun, ScanSummary

    runs = [
        EngineRun("pytsk3", "unavailable", 0),
        EngineRun("photorec", "unavailable", 0),
        EngineRun("png_gap_carver", "unavailable", 0),
        EngineRun("bulk_extractor", bulk_status, 0),
    ]
    summary = ScanSummary(
        source_path=str(tmp_path / "no_file_engines.img"),
        candidates=[],
        engines_used=[r.name for r in runs if r.status == "ran"],
        engines_unavailable=[r.name for r in runs if r.status == "unavailable"],
        engine_runs=runs,
    )
    assert summary.file_check_performed is False
    assert summary.erase_verdict == "not_performed"


def test_verdict_data_found_wins_over_crashed_engine(tmp_path: Path) -> None:
    from app.core.recovery.engine_base import RecoveredFileCandidate
    from app.core.recovery.scan_service import EngineRun, ScanSummary

    cand = RecoveredFileCandidate("pytsk3", str(tmp_path / "secret.txt"), "secret.txt", 128)
    summary = ScanSummary(
        source_path=str(tmp_path / "dirty.img"),
        candidates=[cand],
        engines_used=["pytsk3"],
        engines_unavailable=[],
        engine_runs=[
            EngineRun("pytsk3", "ran", 1),
            EngineRun("photorec", "crashed", 0, "timed out"),
        ],
    )
    assert summary.erase_verdict == "data_found"


def test_verdict_clean_when_only_bulk_extractor_crashes(tmp_path: Path) -> None:
    from app.core.recovery.scan_service import EngineRun, ScanSummary

    summary = ScanSummary(
        source_path=str(tmp_path / "clean_be_crash.img"),
        candidates=[],
        engines_used=["pytsk3"],
        engines_unavailable=[],
        engine_runs=[
            EngineRun("pytsk3", "ran", 0),
            EngineRun("bulk_extractor", "crashed", 0, "boom"),
        ],
    )
    assert summary.erase_verdict == "clean"
    assert summary.engines_crashed == ["bulk_extractor"]


def test_image_before_scan_deletes_image_when_keep_image_false(tmp_path: Path) -> None:
    from app.core.recovery.scan_service import EngineRun, ScanSummary

    image_path = tmp_path / "target.img"
    make_fat16_image_with_deleted_file(str(image_path))
    info = disk_image_info(str(image_path))
    ledger = AuditLedger(tmp_path / "audit.sqlite3", hmac_key=b"test-only-fixed-key")
    imaged_dir = tmp_path / "imaged"

    def _fake_scan(*, source_path: str, output_dir: str, ledger: AuditLedger, **kwargs) -> ScanSummary:
        # Image must still exist on disk while run_recovery_scan runs.
        assert Path(source_path).is_file()
        return ScanSummary(
            source_path=source_path,
            candidates=[],
            engines_used=["pytsk3"],
            engines_unavailable=[],
            engine_runs=[EngineRun("pytsk3", "ran", 0)],
        )

    try:
        with patch("app.core.erasure.post_erase_verification.run_recovery_scan", side_effect=_fake_scan):
            result = run_verified_drive_erase(
                info=info,
                backend=get_backend(),
                standard_id="single_pass_zero",
                ledger=ledger,
                simulation_mode=False,
                user_confirmed=True,
                image_before_scan=True,
                image_dir=imaged_dir,
                keep_image=False,
            )

        assert result.scan_source == "image"
        assert result.scanned_image_path is not None
        assert not Path(result.scanned_image_path).exists()
        assert result.scanned_image_deleted is True
        assert result.scanned_image_sha256 and len(result.scanned_image_sha256) == 64

        pev = [e for e in ledger.get_entries() if e.action == "post_erase_verification"][0]
        assert pev.payload["scan_source"] == "image"
        assert pev.payload["scanned_image_sha256"] == result.scanned_image_sha256
        assert pev.payload["scanned_image_deleted"] is True
    finally:
        ledger.close()


def test_image_before_scan_low_disk_falls_back_to_device_scan(tmp_path: Path) -> None:
    import shutil
    from collections import namedtuple
    from app.core.recovery.scan_service import EngineRun, ScanSummary

    image_path = tmp_path / "low_disk.img"
    image_path.write_bytes(b"\x00" * (512 * 1024))
    info = disk_image_info(str(image_path))
    ledger = AuditLedger(tmp_path / "audit.sqlite3", hmac_key=b"test-only-fixed-key")
    DiskUsage = namedtuple("DiskUsage", ["total", "used", "free"])
    messages: list[str] = []

    def _fake_scan(*, source_path: str, output_dir: str, ledger: AuditLedger, **kwargs) -> ScanSummary:
        assert source_path == str(image_path)
        return ScanSummary(
            source_path=source_path,
            candidates=[],
            engines_used=["pytsk3"],
            engines_unavailable=[],
            engine_runs=[EngineRun("pytsk3", "ran", 0)],
        )

    try:
        with (
            patch(
                "app.core.erasure.post_erase_verification.shutil.disk_usage",
                return_value=DiskUsage(total=10**10, used=10**10 - 1024, free=1024),
            ),
            patch("app.core.erasure.post_erase_verification.image_device_to_file") as mock_image,
            patch("app.core.erasure.post_erase_verification.run_recovery_scan", side_effect=_fake_scan),
        ):
            result = run_verified_drive_erase(
                info=info,
                backend=get_backend(),
                standard_id="single_pass_zero",
                ledger=ledger,
                simulation_mode=False,
                user_confirmed=True,
                progress_cb=lambda *args: messages.append(" ".join(str(a) for a in args)),
                image_before_scan=True,
                image_dir=tmp_path / "imaged",
            )

        mock_image.assert_not_called()
        assert any("Not enough free disk space to image the drive" in m for m in messages)
        assert result.scan_source == "device"
        assert result.scanned_image_path is None
        assert result.scanned_image_deleted is False

        pev = [e for e in ledger.get_entries() if e.action == "post_erase_verification"][0]
        assert pev.payload["scan_source"] == "device"
        assert "imaging_skipped_reason" in pev.payload
        assert "scanned_image_sha256" not in pev.payload
    finally:
        ledger.close()


def test_image_device_to_file_emits_progress_messages(tmp_path: Path, monkeypatch) -> None:
    from app.core.erasure import post_erase_verification as pev_mod

    src = tmp_path / "src.img"
    dst = tmp_path / "dst.img"
    src.write_bytes(b"\x55" * (2 * 1024 * 1024))
    messages: list[str] = []

    monkeypatch.setattr(pev_mod, "_IMAGING_PROGRESS_STEP_BYTES", 512 * 1024)
    monkeypatch.setattr(pev_mod, "CHUNK_SIZE", 256 * 1024)
    monkeypatch.setattr(pev_mod.shutil, "which", lambda _name: None)

    out_path, sha = pev_mod.image_device_to_file(
        str(src),
        dst,
        src.stat().st_size,
        progress_cb=messages.append,
    )
    assert out_path == dst
    assert len(sha) == 64
    assert any(m.startswith("imaging ") and m.endswith("/2 MiB") for m in messages)


def test_verified_erase_skips_scan_when_cancelled_during_erase(tmp_path: Path) -> None:
    image_path = tmp_path / "cancel_erase.img"
    image_path.write_bytes(b"\xAA" * (8 * 1024 * 1024))
    info = disk_image_info(str(image_path))
    ledger = AuditLedger(tmp_path / "audit.sqlite3", hmac_key=b"test-only-fixed-key")
    cancel_event = threading.Event()

    def _on_progress(*args) -> None:
        if args and str(args[0]) == "zero-fill":
            cancel_event.set()

    try:
        with patch("app.core.erasure.post_erase_verification.run_recovery_scan") as mock_scan:
            result = run_verified_drive_erase(
                info=info,
                backend=get_backend(),
                standard_id="single_pass_zero",
                ledger=ledger,
                simulation_mode=False,
                user_confirmed=True,
                progress_cb=_on_progress,
                cancel_event=cancel_event,
            )

        mock_scan.assert_not_called()
        assert result.erase.ok is False
        assert result.erase.cancelled is True
        assert result.recovery_check is None
        assert result.check_performed is False
        assert result.verdict == "not_performed"

        entries = ledger.get_entries()
        assert [e.action for e in entries] == ["drive_erase_started", "drive_erase"]
        assert entries[1].payload["result"] == "CANCELLED"
    finally:
        ledger.close()


def test_recovery_scan_cancel_between_engines_records_skipped_and_incomplete(tmp_path: Path) -> None:
    from app.core.recovery.engine_base import RecoveryEngine
    from app.core.recovery.scan_service import run_recovery_scan

    cancel_event = threading.Event()
    calls: list[str] = []

    class _CancellingEngine(RecoveryEngine):
        name = "pytsk3"

        def is_available(self) -> bool:
            return True

        def scan(self, source_path: str, output_dir: str):
            calls.append(self.name)
            cancel_event.set()
            return []

    class _NeverCalledEngine(RecoveryEngine):
        def __init__(self, name: str) -> None:
            self.name = name

        def is_available(self) -> bool:
            return True

        def scan(self, source_path: str, output_dir: str):
            calls.append(self.name)
            return []

    ledger = AuditLedger(tmp_path / "scan_cancel.sqlite3", hmac_key=b"test-only-fixed-key")
    try:
        summary = run_recovery_scan(
            source_path=str(tmp_path / "img.img"),
            output_dir=str(tmp_path / "out"),
            ledger=ledger,
            engines=[
                _CancellingEngine(),
                _NeverCalledEngine("photorec"),
                _NeverCalledEngine("png_gap_carver"),
                _NeverCalledEngine("bulk_extractor"),
            ],
            cancel_event=cancel_event,
        )
    finally:
        ledger.close()

    assert calls == ["pytsk3"]
    assert summary.check_performed is True
    assert summary.file_check_performed is True
    assert summary.engines_used == ["pytsk3"]
    assert summary.engines_skipped == ["photorec", "png_gap_carver", "bulk_extractor"]
    assert [(r.name, r.status) for r in summary.engine_runs] == [
        ("pytsk3", "ran"),
        ("photorec", "skipped"),
        ("png_gap_carver", "skipped"),
        ("bulk_extractor", "skipped"),
    ]
    assert summary.erase_verdict == "incomplete"


# --- F6: a PhotoRec hit counts only while its bytes could be something other than the fill ---

def _erase_with_last_pass(*, ok=True, mode="exact", bound=0.0, checked=8, total=8) -> DriveEraseResult:
    from app.core.erasure.verifier import VerificationResult

    vr = VerificationResult(
        ok=ok, fill_mode="random", samples_checked=checked, verification_mode=mode,
        total_blocks=total, coverage_upper_bound=bound,
    )
    return DriveEraseResult(
        ok=ok, device_fingerprint="fp", standard_id="single_pass_random", simulation_mode=False,
        effective_target_path="/dev/null", pass_results=[vr],
        error=None if ok else "verification failed",
    )


def _summary_with_hits(
    tmp_path: Path,
    engines: list[str],
    crashed: list[str] = (),
    unavailable: list[str] = (),
):
    from app.core.recovery.engine_base import RecoveredFileCandidate
    from app.core.recovery.scan_service import EngineRun, ScanSummary

    cands = [RecoveredFileCandidate(e, str(tmp_path / f"{e}.bin"), f"{e}.bin", 64) for e in engines]
    names = ["pytsk3", "photorec", "png_gap_carver", "bulk_extractor"]

    def _status(name: str) -> str:
        if name in crashed:
            return "crashed"
        if name in unavailable:
            return "unavailable"
        return "ran"

    runs = [
        EngineRun(n, _status(n), sum(1 for e in engines if e == n))
        for n in names
    ]
    return ScanSummary(
        source_path="img",
        candidates=cands,
        engines_used=[r.name for r in runs if r.status == "ran"],
        engines_unavailable=[r.name for r in runs if r.status == "unavailable"],
        engine_runs=runs,
    )


@pytest.mark.parametrize(
    "erase_kwargs, engines, crashed, unavailable, expected",
    [
        ({"bound": 0.05, "checked": 2, "total": 8}, [], [], [], "clean_sampled"),  # sample only, no hit
        ({"bound": 0.05, "checked": 2, "total": 8}, ["photorec"], [], [], "data_found"),  # sampled pass
        ({}, [], [], [], "clean"),                                               # full, no hit
        ({"ok": False}, ["photorec"], [], [], "data_found"),                     # failed verification
        ({}, ["photorec", "pytsk3"], [], [], "data_found"),                      # another engine also hit
        ({"mode": "entropy"}, ["photorec"], [], [], "data_found"),               # no seed: not exact
        ({}, [], ["pytsk3"], [], "incomplete"),                                  # crash
        ({}, [], [], ["pytsk3"], "incomplete"),                                  # unavailable
        ({}, [], [], ["bulk_extractor"], "clean"),                               # non-verdict unavailable
    ],
)
def test_resolve_post_erase_verdict(
    tmp_path, erase_kwargs, engines, crashed, unavailable, expected
) -> None:
    from app.core.erasure.post_erase_verification import resolve_post_erase_verdict

    verdict = resolve_post_erase_verdict(
        _summary_with_hits(tmp_path, engines, crashed, unavailable), _erase_with_last_pass(**erase_kwargs)
    )
    assert verdict == expected


def test_photorec_hit_after_real_full_readback_still_counts_when_not_compared(tmp_path: Path) -> None:
    image_path = tmp_path / "full.img"
    image_path.write_bytes(b"\xAA" * (256 * 1024))
    info = disk_image_info(str(image_path))
    ledger = AuditLedger(tmp_path / "audit.sqlite3", hmac_key=b"test-only-fixed-key")
    try:
        with patch(
            "app.core.erasure.post_erase_verification.run_recovery_scan",
            return_value=_summary_with_hits(tmp_path, ["photorec"]),
        ):
            result = run_verified_drive_erase(
                info=info, backend=get_backend(), standard_id="single_pass_random", ledger=ledger,
                simulation_mode=False, user_confirmed=True, verify_fraction=1.0,
            )
        assert result.erase.ok
        assert result.verdict == "data_found"
        pev = [e for e in ledger.get_entries() if e.action == "post_erase_verification"][0]
        assert pev.payload["set_aside_as_wipe_fill"] == 0
        assert pev.payload["full_readback_confirmed"] is True
    finally:
        ledger.close()


# --- A failed erase or read-back never ends in "clean" ---

@pytest.mark.parametrize(
    "erase_kwargs, engines, crashed, unavailable, expected",
    [
        ({"ok": False}, [], [], [], "readback_failed"),                       # would have been clean
        ({"ok": False}, [], ["photorec"], [], "readback_failed"),             # would have been incomplete
        ({"ok": False}, [], [], ["pytsk3", "photorec", "png_gap_carver"], "readback_failed"),  # none ran
        ({"ok": False}, ["pytsk3"], [], [], "data_found"),                    # a found file still wins
        ({"ok": False, "cancelled": True}, [], [], [], "clean_sampled"),            # cancel: handled upstream
    ],
)
def test_failed_readback_never_reads_clean(tmp_path, erase_kwargs, engines, crashed, unavailable, expected) -> None:
    from app.core.erasure.post_erase_verification import resolve_post_erase_verdict

    kwargs = dict(erase_kwargs)
    cancelled = kwargs.pop("cancelled", False)
    erase = _erase_with_last_pass(**kwargs)
    erase.cancelled = cancelled
    assert resolve_post_erase_verdict(_summary_with_hits(tmp_path, engines, crashed, unavailable), erase) == expected


def test_report_says_readback_failed_and_keeps_crash_detail(tmp_path: Path) -> None:
    from app.core.reporting.report_builder import build_drive_erase_report

    image_path = tmp_path / "r.img"
    image_path.write_bytes(b"\x00" * 4096)
    report = build_drive_erase_report(
        _erase_with_last_pass(ok=False),
        disk_image_info(str(image_path)),
        _summary_with_hits(tmp_path, [], crashed=["photorec"]),
    )
    assert report.summary["post_erase_verification"]["verdict"] == "readback_failed"
    assert "read-back FAILED" in report.notice and "photorec" in report.notice


# Behaves like Apple's dd on an unreadable block: with conv=noerror it writes zeros and exits 0.
_DD_WITH_READ_ERROR = """#!/bin/sh
for a in "$@"; do case "$a" in of=*) out="${a#of=}";; *noerror*) hide=1;; esac; done
head -c 1048576 /dev/zero > "$out"
[ -n "$hide" ] && exit 0
echo "dd: Input/output error" >&2; exit 1
"""


@pytest.mark.skipif(os.name == "nt", reason="needs a POSIX shell stub")
@pytest.mark.parametrize("with_progress", [True, False])
def test_read_error_while_imaging_is_never_clean(tmp_path: Path, monkeypatch, with_progress: bool) -> None:
    dd = tmp_path / "bin" / "dd"
    dd.parent.mkdir()
    dd.write_text(_DD_WITH_READ_ERROR)
    dd.chmod(0o755)
    monkeypatch.setenv("PATH", f"{dd.parent}{os.pathsep}{os.environ['PATH']}")
    target = tmp_path / "disk.img"
    target.write_bytes(b"\xaa" * (1024 * 1024))
    ledger = AuditLedger(tmp_path / "audit.sqlite3", hmac_key=b"test-key")

    result = run_verified_drive_erase(
        disk_image_info(str(target)),
        get_backend(),
        "single_pass_zero",
        ledger,
        simulation_mode=False,
        user_confirmed=True,
        image_before_scan=True,
        image_dir=tmp_path / "imaged",
        progress_cb=(lambda *_: None) if with_progress else None,
    )

    assert result.erase.ok
    assert result.verdict == "not_performed"
    assert list((tmp_path / "imaged").iterdir()) == []
    entry = [e for e in ledger.get_entries() if e.action == "post_erase_verification"][-1]
    assert "Input/output error" in entry.payload["imaging_skipped_reason"]


@pytest.mark.parametrize("standard", ["single_pass_zero", "single_pass_random"])
@pytest.mark.parametrize("leftover", [False, True])
def test_local_copy_is_compared_in_full_after_a_sampled_readback(tmp_path: Path, standard: str, leftover: bool) -> None:
    """The sample passes either way; only the check of the copy can see the leftover."""
    from app.core.erasure import post_erase_verification as pev

    target = tmp_path / "disk.img"
    target.write_bytes(b"\xaa" * (1024 * 1024))
    real_copy = pev.image_device_to_file

    def copy(source, dest, *args, **kwargs):
        result = real_copy(source, dest, *args, **kwargs)
        if leftover:
            with open(dest, "r+b") as f:
                f.seek(300_000)
                f.write(b"old data")
        return result

    ledger = AuditLedger(tmp_path / "audit.sqlite3", hmac_key=b"test-key")
    with patch.object(pev, "image_device_to_file", copy), patch.object(
        pev, "run_recovery_scan", return_value=_summary_with_hits(tmp_path, [])
    ):
        result = run_verified_drive_erase(
            disk_image_info(str(target)), get_backend(), standard, ledger,
            simulation_mode=False, user_confirmed=True, image_before_scan=True, image_dir=tmp_path / "imaged",
        )
    assert result.erase.ok
    assert result.verdict == ("readback_failed" if leftover else "clean")
    entry = [e for e in ledger.get_entries() if e.action == "post_erase_verification"][-1]
    assert entry.payload["copy_check"]["ok"] is not leftover


def test_failed_readback_is_reported_beside_found_files(tmp_path: Path) -> None:
    from app.core.reporting.report_builder import build_drive_erase_report

    image_path = tmp_path / "r.img"
    image_path.write_bytes(b"\x00" * 4096)
    report = build_drive_erase_report(
        _erase_with_last_pass(ok=False), disk_image_info(str(image_path)), _summary_with_hits(tmp_path, ["pytsk3"])
    )
    check = report.summary["post_erase_verification"]
    assert check["verdict"] == "data_found" and check["readback_ok"] is False
    assert "read-back FAILED" in report.notice
