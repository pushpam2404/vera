"""Unit tests for drive_eraser progress, timing, started-entry auditing, and main() signals."""
from __future__ import annotations

import os
import signal
import threading
from datetime import datetime

import pytest

from app.config.constants import ACTION_DRIVE_ERASE, ACTION_DRIVE_ERASE_STARTED
from app.core.audit.ledger import AuditLedger
from app.core.devices.enumerator import disk_image_info, get_backend
from app.core.erasure import drive_eraser
from app.core.erasure.drive_eraser import run_drive_erase

_TEST_KEY = b"test-only-fixed-key-not-for-production"


def test_run_drive_erase_reports_verify_progress(tmp_path):
    img = tmp_path / "target.img"
    img.write_bytes(b"\xAA" * (8 * 1024 * 1024))
    ledger = AuditLedger(tmp_path / "audit.sqlite3", hmac_key=_TEST_KEY)
    events: list[tuple[str, int, int]] = []
    try:
        res = run_drive_erase(
            disk_image_info(str(img)),
            get_backend(),
            "single_pass_zero",
            ledger,
            simulation_mode=True,
            simulation_scratch_dir=tmp_path / "scratch",
            user_confirmed=True,
            verify_fraction=1.0,
            progress_cb=lambda label, done, total: events.append((label, done, total)),
        )
        assert res.ok
    finally:
        ledger.close()

    verify_events = [e for e in events if e[0].startswith("verify ")]
    assert len(verify_events) == 2
    assert verify_events[0][0] == "verify zero-fill"
    assert [e[1] for e in verify_events] == [1, 2]
    assert [e[2] for e in verify_events] == [2, 2]


def test_run_drive_erase_records_timing_and_started_entry(tmp_path):
    img = tmp_path / "timed.img"
    img.write_bytes(b"\xAA" * (512 * 1024))
    ledger = AuditLedger(tmp_path / "audit.sqlite3", hmac_key=_TEST_KEY)
    try:
        res = run_drive_erase(
            disk_image_info(str(img)),
            get_backend(),
            "nist_800_88_clear",
            ledger,
            simulation_mode=True,
            simulation_scratch_dir=tmp_path / "scratch",
            user_confirmed=True,
        )
        assert res.ok
        entries = ledger.get_entries()
        assert len(entries) == 2
        started, finished = entries[0], entries[1]

        assert started.action == ACTION_DRIVE_ERASE_STARTED
        assert finished.action == ACTION_DRIVE_ERASE
        assert started.target == finished.target

        sp = started.payload
        assert sp["standard"] == "nist_800_88_clear"
        assert sp["simulation_mode"] is True
        assert sp["size_bytes"] == 512 * 1024
        assert sp["target_path"] == str(img)
        datetime.fromisoformat(sp["started_at"])

        fp = finished.payload
        assert fp["started_entry_id"] == started.entry_id
        assert fp["started_at"] == sp["started_at"]
        assert datetime.fromisoformat(fp["finished_at"]) >= datetime.fromisoformat(fp["started_at"])
        assert isinstance(fp["duration_s"], float) and fp["duration_s"] >= 0.0
        assert len(fp["passes"]) == 1
        assert isinstance(fp["passes"][0]["write_s"], float)
        assert isinstance(fp["passes"][0]["verify_s"], float)
        assert ledger.verify_chain().ok
    finally:
        ledger.close()


def test_interrupted_drive_erase_preserves_started_entry(tmp_path, monkeypatch):
    img = tmp_path / "interrupted.img"
    img.write_bytes(b"\xAA" * (256 * 1024))
    ledger = AuditLedger(tmp_path / "audit.sqlite3", hmac_key=_TEST_KEY)

    def _boom(*args, **kwargs):
        raise RuntimeError("simulated mid-write crash")

    monkeypatch.setattr(drive_eraser, "write_pass", _boom)

    try:
        with pytest.raises(RuntimeError, match="simulated mid-write crash"):
            run_drive_erase(
                disk_image_info(str(img)),
                get_backend(),
                "single_pass_zero",
                ledger,
                simulation_mode=True,
                simulation_scratch_dir=tmp_path / "scratch",
                user_confirmed=True,
            )

        entries = ledger.get_entries()
        assert len(entries) == 1
        assert entries[0].action == ACTION_DRIVE_ERASE_STARTED
        assert entries[0].payload["target_path"] == str(img)
        assert ledger.verify_chain().ok
    finally:
        ledger.close()


def test_main_installs_signal_handlers_without_affecting_self_check(monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    import sys
    from PySide6.QtWidgets import QApplication

    import app.main as app_main

    app = QApplication.instance() or QApplication([])
    installed: dict[int, object] = {}
    monkeypatch.setattr(signal, "signal", lambda sig, handler: installed.__setitem__(sig, handler))

    timer = app_main._install_signal_handlers(app)
    try:
        assert signal.SIGINT in installed
        if hasattr(signal, "SIGTERM"):
            assert signal.SIGTERM in installed
        assert timer.isActive()
        assert timer.interval() == 500
    finally:
        timer.stop()

    # --self-check must bypass _install_signal_handlers and exit cleanly.
    installed.clear()
    monkeypatch.setattr(sys, "argv", ["vera", "--self-check"])
    monkeypatch.setattr(app_main, "_self_check", lambda: 0)
    assert app_main.main() == 0
    assert installed == {}


def test_run_drive_erase_throttles_progress_per_phase(tmp_path, monkeypatch):
    from app.core.erasure.verifier import VerificationResult

    img = tmp_path / "throttled.img"
    img.write_bytes(b"\x00" * (256 * 1024))
    ledger = AuditLedger(tmp_path / "audit.sqlite3", hmac_key=_TEST_KEY)

    def _fake_write(file_obj, total_size, fill, chunk_size=0, progress_cb=None, *, seed=None):
        total = 1850
        for i in range(1, total + 1):
            if progress_cb is not None:
                progress_cb(i * 4096, total * 4096)
        return None

    def _fake_verify(file_obj, total_size, fill, **kwargs):
        cb = kwargs.get("progress_cb")
        total = 1850
        for i in range(1, total + 1):
            if cb is not None:
                cb(i, total)
        return VerificationResult(ok=True, fill_mode=fill, samples_checked=total, total_blocks=total)

    monkeypatch.setattr(drive_eraser, "write_pass", _fake_write)
    monkeypatch.setattr(drive_eraser, "verify_pass", _fake_verify)

    events: list[tuple[str, int, int]] = []
    try:
        res = run_drive_erase(
            disk_image_info(str(img)),
            get_backend(),
            "single_pass_zero",
            ledger,
            simulation_mode=True,
            simulation_scratch_dir=tmp_path / "scratch",
            user_confirmed=True,
            progress_cb=lambda label, done, total: events.append((label, done, total)),
        )
        assert res.ok
    finally:
        ledger.close()

    write_events = [e for e in events if e[0] == "zero-fill"]
    verify_events = [e for e in events if e[0] == "verify zero-fill"]
    assert 2 <= len(write_events) <= 101
    assert 2 <= len(verify_events) <= 101
    assert write_events[-1][1] == write_events[-1][2]
    assert verify_events[-1][1] == verify_events[-1][2]


def test_run_drive_erase_cancel_during_write(tmp_path):
    img = tmp_path / "cancel_write.img"
    img.write_bytes(b"\xAA" * (8 * 1024 * 1024))
    ledger = AuditLedger(tmp_path / "audit.sqlite3", hmac_key=_TEST_KEY)
    cancel_event = threading.Event()

    def _on_progress(label: str, done: int, total: int) -> None:
        if label == "zero-fill":
            cancel_event.set()

    try:
        res = run_drive_erase(
            disk_image_info(str(img)),
            get_backend(),
            "single_pass_zero",
            ledger,
            simulation_mode=True,
            simulation_scratch_dir=tmp_path / "scratch",
            user_confirmed=True,
            progress_cb=_on_progress,
            cancel_event=cancel_event,
        )
        assert res.ok is False
        assert res.cancelled is True
        assert res.error is not None
        assert res.error.startswith("erase cancelled before completion (zero-fill, 4194304 of 8388608 written)")

        entries = ledger.get_entries()
        assert len(entries) == 2
        started, finished = entries[0], entries[1]
        assert started.action == ACTION_DRIVE_ERASE_STARTED
        assert finished.action == ACTION_DRIVE_ERASE
        assert finished.payload["result"] == "CANCELLED"
        assert finished.payload["started_entry_id"] == started.entry_id
        assert finished.payload["error"] == res.error
        assert isinstance(finished.payload["duration_s"], float)
        assert ledger.verify_chain().ok
    finally:
        ledger.close()


def test_run_drive_erase_cancel_during_verify(tmp_path):
    img = tmp_path / "cancel_verify.img"
    img.write_bytes(b"\xAA" * (8 * 1024 * 1024))
    ledger = AuditLedger(tmp_path / "audit.sqlite3", hmac_key=_TEST_KEY)
    cancel_event = threading.Event()

    def _on_progress(label: str, done: int, total: int) -> None:
        if label.startswith("verify "):
            cancel_event.set()

    try:
        res = run_drive_erase(
            disk_image_info(str(img)),
            get_backend(),
            "single_pass_zero",
            ledger,
            simulation_mode=True,
            simulation_scratch_dir=tmp_path / "scratch",
            user_confirmed=True,
            verify_fraction=1.0,
            progress_cb=_on_progress,
            cancel_event=cancel_event,
        )
        assert res.ok is False
        assert res.cancelled is True
        assert res.error == "erase cancelled before completion (verify zero-fill, 8388608 of 8388608 written)"

        entries = ledger.get_entries()
        assert len(entries) == 2
        started, finished = entries[0], entries[1]
        assert finished.payload["result"] == "CANCELLED"
        assert finished.payload["started_entry_id"] == started.entry_id
        assert ledger.verify_chain().ok
    finally:
        ledger.close()
