"""Tests for fragmented-file reassembly and bifragment gap carving."""
from __future__ import annotations

import hashlib
import random
import struct
import zlib
from pathlib import Path

import pytest

from app.core.recovery import photorec_engine as pe_mod
from app.core.recovery.reassembly import ByteRun, carve_bifragment_gap, reassemble
from tests.fixtures.fat_image import (
    DELETED_MARKER,
    NUM_FATS,
    RESERVED_SECTORS,
    ROOT_DIR_SECTORS,
    SECTOR,
    _boot_sector,
    _dir_entry,
    _fat16_geometry,
)

PNG_HEADER = b"\x89PNG\r\n\x1a\n"
PNG_FOOTER = b"IEND\xaeB`\x82"


def _make_valid_png(width: int = 64, height: int = 64, seed: int = 42) -> bytes:
    rng = random.Random(seed)
    raw_rows = bytearray()
    for _ in range(height):
        raw_rows.append(0)
        raw_rows.extend(rng.randbytes(width * 3))

    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    idat = zlib.compress(bytes(raw_rows), level=6)
    return PNG_HEADER + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


def _build_bifragmented_fat16_image(
    image_path: Path,
    gap_payload: bytes,
    *,
    size_bytes: int = 16 * 1024 * 1024,
) -> tuple[bytes, int, int, int]:
    """Write a FAT16 image with a deleted PNG split across two non-adjacent clusters
    and `gap_payload` stored in an active file occupying the gap clusters between them.
    """
    png = _make_valid_png()
    total_sectors, spc, spc_fat, first_data = _fat16_geometry(size_bytes)
    cluster_bytes = SECTOR * spc  # 2048 bytes on 16 MiB image

    frag1_len = cluster_bytes * 2  # 4096 bytes
    frag1 = png[:frag1_len]
    frag2 = png[frag1_len:]
    frag1_clusters = (len(frag1) + cluster_bytes - 1) // cluster_bytes
    gap_clusters = max(1, (len(gap_payload) + cluster_bytes - 1) // cluster_bytes)

    fat = bytearray(spc_fat * SECTOR)
    struct.pack_into("<HH", fat, 0, 0xFFF8, 0xFFFF)
    root = bytearray(ROOT_DIR_SECTORS * SECTOR)

    frag1_start = 2
    gap_start = frag1_start + frag1_clusters
    for i in range(gap_clusters):
        c = gap_start + i
        val = 0xFFFF if i == gap_clusters - 1 else c + 1
        struct.pack_into("<H", fat, c * 2, val)
    root[0:32] = _dir_entry("GAP.BIN", gap_start, len(gap_payload))

    frag2_start = gap_start + gap_clusters
    entry = _dir_entry("FRAG.PNG", frag1_start, len(png))
    entry[0] = DELETED_MARKER
    root[32:64] = entry

    def cluster_off(c: int) -> int:
        return (first_data + (c - 2) * spc) * SECTOR

    with open(image_path, "wb") as f:
        f.truncate(size_bytes)
        f.seek(0)
        f.write(_boot_sector("TESTVOL", total_sectors=total_sectors, sectors_per_cluster=spc, sectors_per_fat=spc_fat))
        for copy in range(NUM_FATS):
            f.seek(RESERVED_SECTORS * SECTOR + copy * spc_fat * SECTOR)
            f.write(fat)
        f.seek((RESERVED_SECTORS + NUM_FATS * spc_fat) * SECTOR)
        f.write(root)
        f.seek(cluster_off(frag1_start))
        f.write(frag1)
        f.seek(cluster_off(gap_start))
        f.write(gap_payload)
        f.seek(cluster_off(frag2_start))
        f.write(frag2)

    return png, cluster_off(frag1_start), cluster_off(gap_start), cluster_off(frag2_start)


def test_reassemble_concatenates_known_fragments_byte_exact(tmp_path: Path) -> None:
    img = tmp_path / "bifrag.img"
    gap = b"UNRELATED_GAP_BYTES_" * 200
    png, f1_off, _gap_off, f2_off = _build_bifragmented_fat16_image(img, gap)
    frag1_len = 4096
    frag2_len = len(png) - frag1_len

    out = tmp_path / "rebuilt.png"
    written = reassemble(
        str(img),
        [ByteRun(f1_off, frag1_len), ByteRun(f2_off, frag2_len)],
        str(out),
        attempt_gap_carving=False,
    )

    assert written == len(png)
    assert hashlib.sha256(out.read_bytes()).hexdigest() == hashlib.sha256(png).hexdigest()


@pytest.mark.xfail(
    strict=True,
    reason="carve_bifragment_gap() performs a contiguous header-to-footer slice and includes unrelated gap bytes.",
)
def test_carve_bifragment_gap_reconstructs_bifragmented_file_byte_exact(tmp_path: Path) -> None:
    img = tmp_path / "bifrag.img"
    gap = b"UNRELATED_GAP_BYTES_" * 200
    png, f1_off, _gap_off, f2_off = _build_bifragmented_fat16_image(img, gap)
    frag2_len = len(png) - 4096
    span_len = (f2_off + frag2_len) - f1_off

    carved = carve_bifragment_gap(str(img), f1_off, span_len, PNG_HEADER, PNG_FOOTER)

    assert carved is not None
    assert hashlib.sha256(carved).hexdigest() == hashlib.sha256(png).hexdigest()


def test_carve_bifragment_gap_returns_none_when_header_absent(tmp_path: Path) -> None:
    img = tmp_path / "gap_only.img"
    gap = b"UNRELATED_GAP_BYTES_" * 256
    _png, _f1_off, gap_off, f2_off = _build_bifragmented_fat16_image(img, gap)

    assert carve_bifragment_gap(str(img), gap_off, f2_off - gap_off, PNG_HEADER, PNG_FOOTER) is None


@pytest.mark.xfail(
    strict=True,
    reason=(
        "carve_bifragment_gap() returns trailing bytes when end_sig is missing, and "
        "reassemble(..., attempt_gap_carving=True) injects stray header-bearing gap bytes between runs."
    ),
)
def test_negative_unrelated_gap_and_non_matching_fragments_do_not_false_reassemble(tmp_path: Path) -> None:
    # 1. Header with NO matching footer must not carve trailing unrelated data.
    no_footer_img = tmp_path / "no_footer.img"
    no_footer_img.write_bytes(PNG_HEADER + b"NON_MATCHING_FRAGMENT_" * 200)
    assert carve_bifragment_gap(str(no_footer_img), 0, no_footer_img.stat().st_size, PNG_HEADER, PNG_FOOTER) is None

    # 2. Unrelated gap containing a stray PNG header must not be injected between valid runs.
    img = tmp_path / "stray_gap.img"
    gap_with_stray_sig = b"NOISE_" * 50 + PNG_HEADER + b"CORRUPT_UNRELATED_PAYLOAD" * 80
    png, f1_off, _gap_off, f2_off = _build_bifragmented_fat16_image(img, gap_with_stray_sig)
    out = tmp_path / "reassembled.png"
    reassemble(
        str(img),
        [ByteRun(f1_off, 4096), ByteRun(f2_off, len(png) - 4096)],
        str(out),
        attempt_gap_carving=True,
        file_sig=PNG_HEADER,
    )
    assert hashlib.sha256(out.read_bytes()).hexdigest() == hashlib.sha256(png).hexdigest()


def test_photorec_engine_keeps_gap_carving_disabled(monkeypatch, tmp_path: Path) -> None:
    recup = tmp_path / "recup_dir.1"
    recup.mkdir()
    recovered = recup / "f0000001.png"
    recovered.write_bytes(b"placeholder")
    src = tmp_path / "disk.img"
    src.write_bytes(b"\x00" * 8192)
    report = recup / "report.xml"
    report.write_text(
        "<dfxml><fileobject>"
        "<filename>f0000001.png</filename>"
        "<filesize>4096</filesize>"
        "<byte_runs>"
        "<byte_run offset='0' img_offset='0' len='2048'/>"
        "<byte_run offset='2048' img_offset='4096' len='2048'/>"
        "</byte_runs>"
        "</fileobject></dfxml>"
    )

    seen_flags: list[bool] = []

    def spy_reassemble(source_path, byte_runs, output_path, attempt_gap_carving=False, file_sig=None):
        seen_flags.append(attempt_gap_carving)
        return 4096

    monkeypatch.setattr(pe_mod, "reassemble", spy_reassemble)
    cands = pe_mod.PhotoRecEngine()._parse_report(report, str(src))
    assert len(cands) == 1
    assert seen_flags == [False]
