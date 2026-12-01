"""Unit tests for macOS backend raw-device pathing and unmount (M5/M6)."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from app.core.devices import backend_macos as bm
from app.core.devices.backend_base import DeviceInfo


def _usb_info(path: str = "/dev/disk4") -> DeviceInfo:
    return DeviceInfo(
        path=path,
        display_name="USB Stick",
        size_bytes=1024,
        is_disk_image=False,
        is_removable=True,
        is_internal=False,
        is_system_container=False,
    )


def test_prepare_for_raw_write_runs_diskutil_unmount_disk(monkeypatch):
    calls = []

    def fake_run(cmd, timeout=60.0):
        calls.append(cmd)
        return SimpleNamespace(ok=True, stdout="", stderr="", returncode=0)

    monkeypatch.setattr(bm, "require", lambda name: "/usr/sbin/diskutil")
    monkeypatch.setattr(bm, "run", fake_run)

    actions = bm.MacOSDeviceBackend().prepare_for_raw_write(_usb_info("/dev/disk4"))
    assert calls == [["/usr/sbin/diskutil", "unmountDisk", "disk4"]]
    assert actions == ["diskutil unmountDisk disk4"]


def test_prepare_for_raw_write_raises_on_unmount_failure(monkeypatch):
    monkeypatch.setattr(bm, "require", lambda name: "/usr/sbin/diskutil")
    monkeypatch.setattr(
        bm,
        "run",
        lambda cmd, timeout=60.0: SimpleNamespace(ok=False, stdout="", stderr="Resource busy", returncode=1),
    )

    with pytest.raises(RuntimeError, match="could not unmount disk4"):
        bm.MacOSDeviceBackend().prepare_for_raw_write(_usb_info("/dev/disk4"))


def test_open_raw_uses_unbuffered_rdisk_on_macos(monkeypatch, tmp_path):
    opened = []
    target_file = tmp_path / "fake_rdisk"
    target_file.write_bytes(b"\x00" * 64)
    real_open = open

    def fake_open(path, mode):
        opened.append((path, mode))
        return real_open(target_file, mode)

    monkeypatch.setattr("builtins.open", fake_open)
    with bm.MacOSDeviceBackend().open_raw(_usb_info("/dev/disk4"), "r+b") as f:
        f.write(b"abc")

    assert opened == [("/dev/rdisk4", "r+b")]
