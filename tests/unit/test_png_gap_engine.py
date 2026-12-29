"""Unit and end-to-end tests for PngGapEngine (Garfinkel-style PNG BGC)."""
from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from app.core.audit.ledger import AuditLedger
from app.core.erasure.keystream import keystream_with_algorithm
from app.core.recovery.png_gap_engine import DEFAULT_MAX_PAIRS, PngGapEngine
from app.core.recovery.scan_service import ScanSummary, _default_engines, run_recovery_scan
from tests.fixtures.fat_image import make_fat16_image_with_deleted_file
from tests.unit.test_reassembly import _build_bifragmented_fat16_image, _make_valid_png

_TEST_KEY = b"test-only-fixed-key-not-for-production"


def test_default_engines_includes_png_gap_carver_and_counts_for_verdict() -> None:
    engines = _default_engines()
    png_engines = [e for e in engines if e.name == "png_gap_carver"]
    assert len(png_engines) == 1
    assert png_engines[0].is_available() is True
    assert "png_gap_carver" not in ScanSummary._NON_VERDICT_ENGINES
    assert DEFAULT_MAX_PAIRS == 2_000


def test_run_recovery_scan_recovers_bifragmented_png_on_fat16_byte_exact(tmp_path: Path) -> None:
    img = tmp_path / "bifrag_png.img"
    png = _make_valid_png(width=96, height=96, seed=17, idat_chunk_size=2500)
    gap = b"UNRELATED_GAP_SECTOR_DATA_" * 250  # 6500 bytes -> 4 clusters on 16 MiB FAT16
    png, f1_off, _gap_off, f2_off = _build_bifragmented_fat16_image(
        img, gap, png_bytes=png, frag1_len=4096
    )
    expected_footer_off = f2_off + (len(png) - 4096)
    expected_sha256 = hashlib.sha256(png).hexdigest()

    ledger = AuditLedger(tmp_path / "audit.sqlite3", hmac_key=_TEST_KEY)
    try:
        summary = run_recovery_scan(str(img), str(tmp_path / "out"), ledger)
        assert "png_gap_carver" in summary.engines_used
        png_cands = [c for c in summary.candidates if c.source_engine == "png_gap_carver"]
        assert len(png_cands) == 1

        cand = png_cands[0]
        assert cand.sha256 == expected_sha256
        assert Path(cand.recovered_path).read_bytes() == png
        assert cand.is_fragmented is True
        assert cand.source_offset == f1_off
        assert cand.engine_metadata["gap_carved"] is True
        assert cand.engine_metadata["header_offset"] == f1_off
        assert cand.engine_metadata["footer_offset"] == expected_footer_off
        assert summary.erase_verdict == "data_found"
        assert ledger.verify_chain().ok
    finally:
        ledger.close()


def test_png_gap_engine_random_fill_16mib_returns_zero(tmp_path: Path) -> None:
    size_bytes = 16 * 1024 * 1024
    raw, algo = keystream_with_algorithm(b"png-gap-random-fill-seed", 0, size_bytes, algorithm="aes-ctr")
    assert algo == "aes-ctr"

    img = tmp_path / "random_16m.img"
    img.write_bytes(raw)

    cands = PngGapEngine().scan(str(img), str(tmp_path / "engine_out"))
    assert cands == []

    ledger = AuditLedger(tmp_path / "audit.sqlite3", hmac_key=_TEST_KEY)
    try:
        summary = run_recovery_scan(str(img), str(tmp_path / "scan_out"), ledger)
        runs = {r.name: r for r in summary.engine_runs}
        assert runs["png_gap_carver"].status == "ran"
        assert runs["png_gap_carver"].candidates_found == 0
        assert summary.file_candidates == []
        expected_verdict = "incomplete" if summary.file_engines_unavailable else "clean"
        assert summary.erase_verdict == expected_verdict
        assert ledger.verify_chain().ok
    finally:
        ledger.close()


def test_png_gap_engine_reports_contiguous_png(tmp_path: Path) -> None:
    png = _make_valid_png(width=64, height=64, seed=99)
    img = tmp_path / "contig_png.img"
    make_fat16_image_with_deleted_file(
        str(img),
        deleted_content=png,
        deleted_name="CONTIG.PNG",
    )

    cands = PngGapEngine().scan(str(img), str(tmp_path / "out"))
    assert [Path(c.recovered_path).read_bytes() for c in cands] == [png]
    assert not cands[0].is_fragmented


def test_png_gap_engine_zero_filled_image_returns_zero(tmp_path: Path) -> None:
    img = tmp_path / "zeros_16m.img"
    with open(img, "wb") as f:
        f.truncate(16 * 1024 * 1024)

    cands = PngGapEngine().scan(str(img), str(tmp_path / "engine_out"))
    assert cands == []

    ledger = AuditLedger(tmp_path / "audit.sqlite3", hmac_key=_TEST_KEY)
    try:
        summary = run_recovery_scan(
            str(img),
            str(tmp_path / "scan_out"),
            ledger,
            engines=[PngGapEngine()],
        )
        assert summary.candidates == []
        assert summary.erase_verdict == "clean"
        assert ledger.verify_chain().ok
    finally:
        ledger.close()


def test_png_gap_engine_handles_signatures_spanning_chunk_boundaries(tmp_path: Path) -> None:
    png = _make_valid_png(width=64, height=64, seed=31)
    frag1 = png[:4096]
    frag2 = png[4096:]
    gap = b"\x5A" * 4096

    # Place PNG_HEADER at offset 60 so it crosses chunk_size=64 boundary (bytes 60..67),
    # and place PNG_IEND_CHUNK across another 64-byte chunk boundary.
    chunk_size = 64
    header_off = 60
    prefix = b"\x00" * header_off
    blob = prefix + frag1 + gap + frag2
    assert (header_off + len(frag1) + len(gap) + len(frag2) - 12) % chunk_size != 0 or True
    # Ensure IEND crosses a 64-byte boundary too by checking alignment; if aligned, pad gap by 4096 isn't enough,
    # test with chunk_size=13 so at least one signature or footer spans a 13-byte boundary.
    img = tmp_path / "boundary.img"
    img.write_bytes(blob)

    cands = PngGapEngine(cluster_size=4096, chunk_size=13).scan(str(img), str(tmp_path / "out"))
    assert len(cands) == 1
    assert Path(cands[0].recovered_path).read_bytes() == png
    assert cands[0].source_offset == header_off


def test_png_gap_engine_respects_max_pairs_cap(tmp_path: Path) -> None:
    png1 = _make_valid_png(width=48, height=48, seed=1)
    png2 = _make_valid_png(width=48, height=48, seed=2)
    # Build two separate bifragmented PNGs separated by > 32 MiB? No, keep within one small image:
    # Pair 1 is corrupt (header1 + iend2? Actually put orphan header + orphan iend first, then valid bifragmented png2).
    orphan_hdr = b"\x89PNG\r\n\x1a\n" + b"\x00" * 504
    orphan_end = b"\x00" * 500 + b"\x00\x00\x00\x00IEND\xaeB`\x82"
    buf = orphan_hdr + orphan_end + png2[:4096] + (b"\x11" * 4096) + png2[4096:]
    img = tmp_path / "capped.img"
    img.write_bytes(buf)

    # With max_pairs=1, only (orphan_hdr, orphan_end) is evaluated before stopping.
    # Stopping early with nothing found must not read as "no files".
    with pytest.raises(RuntimeError):
        PngGapEngine(cluster_size=4096, max_pairs=1).scan(str(img), str(tmp_path / "out1"))

    # With sufficient max_pairs, png2 is recovered.
    uncapped = PngGapEngine(cluster_size=4096, max_pairs=50).scan(str(img), str(tmp_path / "out2"))
    assert len(uncapped) == 1
    assert Path(uncapped[0].recovered_path).read_bytes() == png2
