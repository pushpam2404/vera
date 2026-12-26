"""A PhotoRec hit is set aside only when every byte is provably the wipe's own fill."""
from __future__ import annotations

import io
from types import SimpleNamespace

import pytest

from app.core.erasure import fill_check
from app.core.erasure.fill_check import mark_wipe_fill_hits
from app.core.erasure.keystream import keystream_with_algorithm
from app.core.erasure.post_erase_verification import resolve_post_erase_verdict
from app.core.erasure.verifier import VerificationResult
from app.core.recovery import photorec_engine
from app.core.recovery.engine_base import RecoveredFileCandidate
from app.core.recovery.scan_service import EngineRun, ScanSummary
from app.utils.subprocess_utils import CommandResult

SEED = b"s" * 32
SIZE = 64 * 1024


def _erase(ok: bool = True, mode: str = "exact", full: bool = True) -> SimpleNamespace:
    final = VerificationResult(
        ok=ok,
        fill_mode="random",
        samples_checked=16 if full else 4,
        total_blocks=16,
        coverage_upper_bound=0.0 if full else 0.5,
        seed_hex=SEED.hex(),
        keystream_algorithm="aes-ctr",
        verification_mode=mode,
    )
    return SimpleNamespace(ok=ok, cancelled=False, pass_results=[final])


def _hit(tmp_path, source: bytes, runs, size: int, copy: bytes | None = None) -> RecoveredFileCandidate:
    recovered = tmp_path / "f.swf"
    offset = runs[0][0] if runs and runs[0][0] is not None else 0
    recovered.write_bytes(copy if copy is not None else source[offset : offset + size])
    return RecoveredFileCandidate("photorec", str(recovered), "f.swf", size, engine_metadata={"byte_runs": runs})


def _run(tmp_path, candidate, source: bytes, erase) -> str:
    image = tmp_path / "s.img"
    image.write_bytes(source)
    mark_wipe_fill_hits([candidate], str(image), erase, len(source))
    return candidate.fill_check


def _verdict(candidate, erase, crashed: bool = False) -> str:
    runs = [EngineRun("photorec", "ran", 1)] + ([EngineRun("pytsk3", "crashed", 0)] if crashed else [])
    return resolve_post_erase_verdict(ScanSummary("s", [candidate], ["photorec"], [], runs), erase)


@pytest.fixture
def fill() -> bytes:
    return keystream_with_algorithm(SEED, 0, SIZE, algorithm="aes-ctr")[0]


def test_fill_hit_is_set_aside_and_other_rules_still_apply(tmp_path, fill):
    hit = _hit(tmp_path, fill, [(5120, 4096), (20480, 512)], 4600, copy=fill[5120:9216] + fill[20480:20984])
    assert _run(tmp_path, hit, fill, _erase(full=False)) == "match"
    assert _verdict(hit, _erase(full=False)) == "clean_sampled"
    assert _verdict(hit, _erase()) == "clean"
    assert _verdict(hit, _erase(full=False), crashed=True) == "incomplete"
    assert _verdict(hit, _erase(ok=False, full=False)) == "readback_failed"


@pytest.mark.parametrize("dirty_at", [5120, 9215])  # a planted file overlapping either end of the range
def test_any_differing_byte_is_data_found_even_after_full(tmp_path, fill, dirty_at):
    source = bytearray(fill)
    source[dirty_at] ^= 0xFF
    hit = _hit(tmp_path, bytes(source), [(5120, 4096)], 4096)
    assert _run(tmp_path, hit, bytes(source), _erase()) == "mismatch"
    assert _verdict(hit, _erase()) == "data_found"
    assert _verdict(hit, _erase(), crashed=True) == "data_found"


@pytest.mark.parametrize(
    "runs,size",
    [
        ([], 4096),
        ([(None, 4096)], 4096),
        ([(0, None)], 4096),
        ([(SIZE, 4096)], 4096),  # starts past the end
        ([(0, 512)], 4096),  # runs shorter than the file
    ],
)
def test_uncomparable_hit_stays_counted(tmp_path, fill, runs, size):
    hit = _hit(tmp_path, fill, runs, size, copy=b"x" * size)
    assert _run(tmp_path, hit, fill, _erase()) == "not_compared"
    assert _verdict(hit, _erase(full=False)) == "data_found"
    mark_wipe_fill_hits([hit], str(tmp_path / "s.img"), _erase(), SIZE, every_byte_matched=True)
    assert hit.fill_check == "covered"
    assert _verdict(hit, _erase()) == "clean"


def _eof_hit(tmp_path, fill, wrong_at: int | None = None) -> RecoveredFileCandidate:
    """A run 1000 bytes past the end; PhotoRec pads the recovered copy with zeros."""
    inside = bytearray(fill[SIZE - 5000 :])
    if wrong_at is not None:
        inside[wrong_at] ^= 1
    return _hit(tmp_path, fill, [(SIZE - 5000, 6000)], 6000, copy=bytes(inside) + bytes(1000))


def test_run_past_the_end_compares_only_what_exists(tmp_path, fill):
    assert _run(tmp_path, _eof_hit(tmp_path, fill), fill, _erase()) == "match"
    dirty = bytearray(fill)
    dirty[SIZE - 100] ^= 1
    hit = _eof_hit(tmp_path, fill, wrong_at=4900)
    assert _run(tmp_path, hit, bytes(dirty), _erase()) == "mismatch"


@pytest.mark.parametrize("image_size", [SIZE - 512, SIZE + 4096])
def test_short_read_or_size_mismatch_is_not_compared(tmp_path, fill, image_size):
    image = tmp_path / "s.img"
    image.write_bytes((fill + bytes(4096))[:image_size])
    hit = _eof_hit(tmp_path, fill)
    mark_wipe_fill_hits([hit], str(image), _erase(), SIZE)
    assert hit.fill_check == "not_compared"


def test_source_that_reads_short_before_the_wiped_size_is_not_compared(tmp_path, fill, monkeypatch):
    image = tmp_path / "s.img"
    image.write_bytes(fill)
    hit = _eof_hit(tmp_path, fill)
    monkeypatch.setattr(fill_check, "open", lambda p, m: io.BytesIO(fill[:-512]) if p == str(image) else open(p, m), raising=False)
    mark_wipe_fill_hits([hit], str(image), _erase(), SIZE)
    assert hit.fill_check == "not_compared"


def test_copy_that_differs_from_the_runs_no_fill_or_read_error_is_not_compared(tmp_path, fill):
    wrong_copy = _hit(tmp_path, fill, [(0, 4096)], 4096, copy=b"x" * 4096)
    assert _run(tmp_path, wrong_copy, fill, _erase()) == "not_compared"
    assert _run(tmp_path, _hit(tmp_path, fill, [(0, 4096)], 4096), fill, _erase(mode="entropy")) == "not_compared"
    unreadable = _hit(tmp_path, fill, [(0, 4096)], 4096)
    mark_wipe_fill_hits([unreadable], str(tmp_path / "missing.img"), _erase(), SIZE)
    assert unreadable.fill_check == "not_compared"


@pytest.mark.parametrize("returncode", [1, 0])  # failed run; clean exit without a report
def test_failed_photorec_run_raises_instead_of_reporting_no_files(tmp_path, monkeypatch, returncode):
    stale = tmp_path / "recup_dir.1"
    stale.mkdir()
    (stale / "report.xml").write_text("<dfxml/>")
    monkeypatch.setattr(photorec_engine, "photorec_binary", lambda: "photorec")
    monkeypatch.setattr(photorec_engine, "run", lambda *a, **k: CommandResult(returncode, "", ""))
    with pytest.raises(RuntimeError):
        photorec_engine.PhotoRecEngine().scan(str(tmp_path / "s.img"), str(tmp_path))
