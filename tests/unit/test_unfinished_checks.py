"""A check that failed, stopped early or lost its target must never read as clean."""
from __future__ import annotations

import errno
import os
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.core.audit.ledger import AuditLedger
from app.core.devices.enumerator import disk_image_info, get_backend
from app.core.erasure import drive_eraser, post_erase_verification as pev
from app.core.erasure.verifier import resolve_sampling_plan, verify_pass
from app.core.recovery import tsk_engine
from app.core.recovery.photorec_engine import PhotoRecEngine
from app.core.recovery.scan_service import EngineRun, ScanSummary

SIZE = 1024 * 1024


@pytest.fixture
def image(tmp_path: Path) -> Path:
    path = tmp_path / "disk.img"
    path.write_bytes(b"\xaa" * SIZE)
    return path


def _wipe(tmp_path: Path, image: Path, info=None, **kwargs):
    ledger = AuditLedger(tmp_path / "audit.sqlite3", hmac_key=b"test-only-fixed-key")
    try:
        return pev.run_verified_drive_erase(
            info or disk_image_info(str(image)), get_backend(), "single_pass_random", ledger,
            simulation_mode=False, user_confirmed=True, image_dir=tmp_path / "copies", **kwargs,
        )
    finally:
        ledger.close()


def _scan(monkeypatch, during=lambda source: None) -> None:
    def run_recovery_scan(*, source_path, **kwargs):
        during(source_path)
        return ScanSummary(source_path, [], ["photorec"], [], [EngineRun("photorec", "ran", 0)])

    monkeypatch.setattr(pev, "run_recovery_scan", run_recovery_scan)


def test_control_is_clean(tmp_path, image, monkeypatch):
    _scan(monkeypatch)
    assert _wipe(tmp_path, image, image_before_scan=True).verdict == "clean"


@pytest.mark.parametrize("size", [0, -1])
def test_unknown_size_is_refused_before_any_write(tmp_path, image, size):
    info = replace(disk_image_info(str(image)), size_bytes=size)
    with pytest.raises(ValueError):
        _wipe(tmp_path, image, info)
    assert image.read_bytes() == b"\xaa" * SIZE


def test_readback_of_nothing_does_not_pass(image):
    with open(image, "rb") as f:
        assert not verify_pass(f, 0, "zero").ok


@pytest.mark.parametrize("name,code,ok", [("fsync", errno.EIO, False), ("full", errno.EIO, False), ("full", errno.ENOTTY, True)])
def test_failed_flush_fails_the_wipe(tmp_path, image, monkeypatch, name, code, ok):
    fcntl = pytest.importorskip("fcntl")

    def refuse(*args):
        raise OSError(code, os.strerror(code))

    if name == "fsync":
        monkeypatch.setattr(drive_eraser.os, "fsync", refuse)
    else:
        monkeypatch.setattr(fcntl, "F_FULLFSYNC", 51, raising=False)
        monkeypatch.setattr(fcntl, "fcntl", refuse)
    _scan(monkeypatch)
    assert _wipe(tmp_path, image).verdict == ("clean" if ok else "readback_failed")


def test_image_that_grew_after_selection_is_not_written(tmp_path, image, monkeypatch):
    info = disk_image_info(str(image))
    with open(image, "ab") as f:
        f.write(b"\xaa" * 4096)
    _scan(monkeypatch)
    assert _wipe(tmp_path, image, info).verdict == "readback_failed"
    assert image.read_bytes() == b"\xaa" * (SIZE + 4096)


def _swap(image: Path) -> None:
    other = image.with_suffix(".old")
    other.write_bytes(b"\xaa" * SIZE)
    os.replace(other, image)


@pytest.mark.skipif(os.name == "nt", reason="Windows does not let an open file be replaced")
@pytest.mark.parametrize("change", [_swap, lambda p: os.truncate(p, SIZE // 2)])
def test_image_replaced_or_resized_after_its_readback(tmp_path, image, monkeypatch, change):
    real = drive_eraser.verify_pass

    def verify_then_change(*args, **kwargs):
        result = real(*args, **kwargs)
        change(image)
        return result

    monkeypatch.setattr(drive_eraser, "verify_pass", verify_then_change)
    _scan(monkeypatch)
    assert _wipe(tmp_path, image).verdict == "readback_failed"


def test_image_replaced_during_the_scan(tmp_path, image, monkeypatch):
    _scan(monkeypatch, during=lambda source: _swap(image))
    assert _wipe(tmp_path, image).verdict == "incomplete"


@pytest.mark.parametrize("change", [lambda p: os.truncate(p, SIZE // 2), lambda p: Path(p).write_bytes(bytes(SIZE)), os.remove])
def test_local_copy_changed_during_the_scan(tmp_path, image, monkeypatch, change):
    _scan(monkeypatch, during=change)
    assert _wipe(tmp_path, image, image_before_scan=True).verdict == "incomplete"


def test_photorec_file_that_vanished_still_counts(tmp_path):
    report = tmp_path / "report.xml"
    report.write_text("<dfxml><fileobject><filename>f1.jpg</filename><filesize>9</filesize></fileobject></dfxml>")
    assert [c.suggested_name for c in PhotoRecEngine()._parse_report(report, "s.img")] == ["f1.jpg"]


def _tsk(monkeypatch, filesystem=None, img_info=lambda path: None):
    monkeypatch.setattr(tsk_engine, "pytsk3", SimpleNamespace(Img_Info=img_info))
    monkeypatch.setattr(tsk_engine, "_PYTSK3_AVAILABLE", True)
    monkeypatch.setattr(tsk_engine, "_open_filesystems", lambda img: [filesystem])


def _unreadable(*args, **kwargs):
    raise OSError(errno.EIO, "read error")


def test_pytsk3_read_errors_are_not_no_files(tmp_path, monkeypatch):
    _tsk(monkeypatch, img_info=_unreadable)
    with pytest.raises(OSError):
        tsk_engine.TskEngine().scan("s.img", str(tmp_path))
    _tsk(monkeypatch, filesystem=SimpleNamespace(open_dir=_unreadable))
    with pytest.raises(RuntimeError):
        tsk_engine.TskEngine().scan("s.img", str(tmp_path))


def test_a_fraction_is_never_labelled_full():
    assert resolve_sampling_plan(SIZE, 4096, fraction=0.5, sampling_policy="full").policy == "custom_fraction"
