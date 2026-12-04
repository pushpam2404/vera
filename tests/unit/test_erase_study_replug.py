"""erase_study: replug polling, ground-truth manifest + per-engine report."""
from __future__ import annotations

import io
import json
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.core.devices.backend_base import DeviceInfo
from app.core.recovery.engine_base import RecoveredFileCandidate
from app.core.recovery.scan_service import EngineRun
from scripts.experiments.erase_study import (
    ReplugError,
    ground_truth_report,
    load_ground_truth_manifest,
    wait_for_replug,
)
from scripts.tools.make_ground_truth_set import make_ground_truth_set

STICK = DeviceInfo(
    path="/dev/disk4",
    display_name="SanDisk Cruzer",
    size_bytes=8_000_000_000,
    is_disk_image=False,
    is_removable=True,
    is_internal=False,
    is_system_container=False,
    model="SanDisk Cruzer",
)
OTHER = replace(STICK, path="/dev/disk2", display_name="Other", model="Other")


class FakeBackend:
    def __init__(self, sequence):
        self._seq = list(sequence)

    def list_devices(self):
        item = self._seq.pop(0) if len(self._seq) > 1 else self._seq[0]
        if isinstance(item, Exception):
            raise item
        return item


class FakeClock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += s


def _wait(backend, timeout=600.0):
    clock = FakeClock()
    return wait_for_replug(backend, STICK, timeout_s=timeout, sleep=clock.sleep, clock=clock, log=io.StringIO())


def test_replug_returns_new_path_after_gone_then_back() -> None:
    moved = replace(STICK, path="/dev/disk5")
    backend = FakeBackend([
        [OTHER, STICK],          # initial ambiguity check
        [OTHER, STICK],          # still present
        RuntimeError("diskutil busy"),
        [OTHER],                 # gone
        [OTHER, replace(STICK, path="/dev/disk5", size_bytes=0)],  # attaching, size 0 -> no match
        [OTHER, moved],          # back
    ])
    assert _wait(backend).path == "/dev/disk5"


def test_replug_ambiguous_reappearance_fails_loudly() -> None:
    backend = FakeBackend([
        [STICK],
        [],
        [replace(STICK, path="/dev/disk5"), replace(STICK, path="/dev/disk6")],
    ])
    with pytest.raises(ReplugError, match="refusing to guess"):
        _wait(backend)


def test_replug_ambiguous_before_unplug_fails() -> None:
    backend = FakeBackend([[STICK, replace(STICK, path="/dev/disk6")]])
    with pytest.raises(ReplugError, match="before unplugging"):
        _wait(backend)


def test_replug_timeout_never_unplugged() -> None:
    with pytest.raises(ReplugError, match="disappear"):
        _wait(FakeBackend([[STICK]]), timeout=5)


def test_replug_timeout_never_returns() -> None:
    with pytest.raises(ReplugError, match="reappear"):
        _wait(FakeBackend([[STICK], [STICK], []]), timeout=5)


def _cand(engine: str, sha: str | None) -> RecoveredFileCandidate:
    c = RecoveredFileCandidate(source_engine=engine, recovered_path="x", suggested_name="x", size_bytes=1)
    c.sha256 = sha
    return c


def test_ground_truth_report_breaks_down_per_engine() -> None:
    a, b, c = "a" * 64, "b" * 64, "c" * 64
    summary = SimpleNamespace(
        engine_runs=[
            EngineRun("pytsk3", "ran", 2),
            EngineRun("photorec", "ran", 2),
            EngineRun("png_gap_carver", "ran", 0),
            EngineRun("bulk_extractor", "unavailable", 0),
        ],
        candidates=[_cand("pytsk3", a), _cand("pytsk3", "f" * 64), _cand("photorec", a), _cand("photorec", b)],
    )
    rep = ground_truth_report(summary, {a, b, c})
    assert rep["match_rule"] == "exact_sha256"
    assert rep["recovered_any"] == [a, b]
    assert rep["not_recovered"] == [c]
    assert rep["by_engine"]["pytsk3"] == {"status": "ran", "recovered": [a], "count": 1}
    assert rep["by_engine"]["photorec"]["recovered"] == [a, b]
    assert rep["by_engine"]["png_gap_carver"] == {"status": "ran", "recovered": [], "count": 0}
    assert rep["by_engine"]["bulk_extractor"]["status"] == "unavailable"


def test_make_ground_truth_set_manifest_round_trips(tmp_path: Path) -> None:
    manifest = make_ground_truth_set(tmp_path, count=4, seed=3)
    assert [m["kind"] for m in manifest] == ["png", "jpeg", "pdf", "txt"]
    loaded = load_ground_truth_manifest(tmp_path / "manifest.json")
    assert loaded == manifest
    heads = {m["kind"]: (tmp_path / "files" / m["name"]).read_bytes()[:4] for m in manifest}
    assert heads["png"] == b"\x89PNG" and heads["jpeg"][:2] == b"\xff\xd8" and heads["pdf"] == b"%PDF"
    assert len({m["sha256"] for m in manifest}) == 4


def test_load_ground_truth_manifest_rejects_bad_sha(tmp_path: Path) -> None:
    p = tmp_path / "m.json"
    p.write_text(json.dumps([{"name": "x", "sha256": "nothex", "size": 1, "kind": "txt"}]))
    with pytest.raises(ValueError, match="64 hex"):
        load_ground_truth_manifest(p)


def test_replug_matches_identifier_fallback_name() -> None:
    bare = replace(STICK, display_name="disk4", model=None)
    back = replace(bare, path="/dev/disk5", display_name="disk5")
    clock = FakeClock()
    got = wait_for_replug(FakeBackend([[bare], [], [back]]), bare, sleep=clock.sleep, clock=clock, log=io.StringIO())
    assert got.path == "/dev/disk5"
