"""Tests for fragmented-file reassembly and Garfinkel-style PNG bifragment gap carving."""
from __future__ import annotations

import hashlib
import random
import struct
import zlib
from pathlib import Path

import pytest

from app.core.recovery import photorec_engine as pe_mod
from app.core.recovery.reassembly import (
    ByteRun,
    PNG_FOOTER,
    PNG_HEADER,
    carve_bifragment_gap,
    carve_png_bifragment_gap,
    reassemble,
    validate_png_bytes,
)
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


def _chunk(tag: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(tag + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)


def _make_valid_png(
    width: int = 64,
    height: int = 64,
    seed: int = 42,
    *,
    idat_chunk_size: int | None = None,
) -> bytes:
    rng = random.Random(seed)
    raw_rows = bytearray()
    for _ in range(height):
        raw_rows.append(0)
        raw_rows.extend(rng.randbytes(width * 3))

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    idat_full = zlib.compress(bytes(raw_rows), level=6)
    if idat_chunk_size is None:
        idat_chunks = _chunk(b"IDAT", idat_full)
    else:
        idat_chunks = b"".join(
            _chunk(b"IDAT", idat_full[i : i + idat_chunk_size])
            for i in range(0, len(idat_full), idat_chunk_size)
        )
    return PNG_HEADER + _chunk(b"IHDR", ihdr) + idat_chunks + _chunk(b"IEND", b"")


def _build_bifragmented_fat16_image(
    image_path: Path,
    gap_payload: bytes,
    *,
    size_bytes: int = 16 * 1024 * 1024,
    png_bytes: bytes | None = None,
    frag1_len: int | None = None,
) -> tuple[bytes, int, int, int]:
    """Write a FAT16 image with a deleted PNG split across two non-adjacent clusters
    and `gap_payload` stored in an active file occupying the gap clusters between them.
    """
    png = png_bytes if png_bytes is not None else _make_valid_png()
    total_sectors, spc, spc_fat, first_data = _fat16_geometry(size_bytes)
    cluster_bytes = SECTOR * spc  # 2048 bytes on 16 MiB image

    if frag1_len is None:
        frag1_len = cluster_bytes * 2  # 4096 bytes on 16 MiB image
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


def test_carve_bifragment_gap_reconstructs_bifragmented_file_byte_exact(tmp_path: Path) -> None:
    img = tmp_path / "bifrag.img"
    gap = b"UNRELATED_GAP_BYTES_" * 200
    png, f1_off, _gap_off, f2_off = _build_bifragmented_fat16_image(img, gap)
    frag2_len = len(png) - 4096
    span_len = (f2_off + frag2_len) - f1_off

    carved = carve_bifragment_gap(str(img), f1_off, span_len, PNG_HEADER, PNG_FOOTER)

    assert carved is not None
    assert hashlib.sha256(carved).hexdigest() == hashlib.sha256(png).hexdigest()


def test_carve_png_bifragment_gap_reconstructs_exact_with_explicit_cluster_size(tmp_path: Path) -> None:
    img = tmp_path / "bifrag_multi_idat.img"
    png = _make_valid_png(width=96, height=96, seed=7, idat_chunk_size=3000)
    gap = b"GAP_PAYLOAD_" * 500  # 6000 bytes -> 3 clusters (6144 bytes) on 16 MiB FAT16
    png, f1_off, _gap_off, f2_off = _build_bifragmented_fat16_image(
        img, gap, png_bytes=png, frag1_len=4096
    )
    footer_off = f2_off + (len(png) - 4096)

    carved = carve_png_bifragment_gap(
        str(img),
        f1_off,
        footer_off,
        cluster_size=2048,
        max_gap_bytes=64 * 1024,
    )

    assert carved is not None
    assert hashlib.sha256(carved).hexdigest() == hashlib.sha256(png).hexdigest()


def test_carve_png_bifragment_gap_split_on_chunk_header_and_crc_boundaries(tmp_path: Path) -> None:
    # Build a PNG whose first IDAT chunk starts right before, inside, or after a 512-byte boundary
    base_png = _make_valid_png(width=48, height=48, seed=11, idat_chunk_size=1500)
    # Chunk 1 (IHDR) ends at 33; put a tEXt padding chunk so IDAT_1 starts at 512 (exact boundary),
    # 509 (header split 3+5), and IDAT_1 ends at 2046 (CRC split 2+2).
    ihdr_end = 8 + 25
    # tEXt chunk has 12 bytes overhead + data; to make next chunk start at 512, data_len = 512 - 33 - 12 = 467
    pad_to_512 = _chunk(b"tEXt", b"k\x00" + b"a" * 465)
    rest = base_png[ihdr_end:]
    png_exact = base_png[:ihdr_end] + pad_to_512 + rest
    assert len(base_png[:ihdr_end] + pad_to_512) == 512

    for split_offset in (512, 509):
        img = tmp_path / f"split_{split_offset}.img"
        # Place split_offset at byte 512 (when pad ends at 512, or shift pad by 3 bytes for 509)
        if split_offset == 509:
            pad_509 = _chunk(b"tEXt", b"k\x00" + b"a" * 462)
            png_test = base_png[:ihdr_end] + pad_509 + rest
        else:
            png_test = png_exact
        # Split at 512 (exact chunk boundary for png_exact; inside 8-byte header for split_offset=509)
        gap = b"\xAA" * 1024
        buf = bytearray(png_test[:512] + gap + png_test[512:])
        img.write_bytes(bytes(buf))
        carved = carve_png_bifragment_gap(str(img), 0, len(buf), cluster_size=512, max_gap_bytes=4096)
        assert carved == png_test

    # Also test split inside the 4-byte CRC of a chunk (chunk ends at 514, split at 512 -> 2 bytes CRC in frag1, 2 in frag2)
    pad_514 = _chunk(b"tEXt", b"k\x00" + b"a" * 467)
    png_crc = base_png[:ihdr_end] + pad_514 + rest
    # Make first IDAT end at 2050 so split at 2048 splits its CRC 2+2:
    # prefix up to rest is 512 bytes; chunk overhead is 12 -> IDAT data len = 2050 - 512 - 12 = 1526
    png_crc = _make_valid_png(width=48, height=48, seed=11, idat_chunk_size=1526)
    png_crc = png_crc[:ihdr_end] + pad_514 + png_crc[ihdr_end:]
    img_crc = tmp_path / "split_crc.img"
    buf_crc = png_crc[:2048] + (b"\xBB" * 1024) + png_crc[2048:]
    img_crc.write_bytes(buf_crc)
    carved_crc = carve_png_bifragment_gap(str(img_crc), 0, len(buf_crc), cluster_size=512, max_gap_bytes=4096)
    assert carved_crc == png_crc


def test_carve_bifragment_gap_returns_none_when_header_absent(tmp_path: Path) -> None:
    img = tmp_path / "gap_only.img"
    gap = b"UNRELATED_GAP_BYTES_" * 256
    _png, _f1_off, gap_off, f2_off = _build_bifragmented_fat16_image(img, gap)

    assert carve_bifragment_gap(str(img), gap_off, f2_off - gap_off, PNG_HEADER, PNG_FOOTER) is None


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

    # 3. Non-matching frag1 + frag2 from two different PNGs must return None, never a best guess.
    png_a = _make_valid_png(width=64, height=64, seed=1)
    png_b = _make_valid_png(width=64, height=64, seed=2)
    mismatch_img = tmp_path / "mismatch.img"
    mismatch_bytes = png_a[:4096] + (b"\xCC" * 2048) + png_b[4096:]
    mismatch_img.write_bytes(mismatch_bytes)
    assert carve_png_bifragment_gap(str(mismatch_img), 0, len(mismatch_bytes), cluster_size=2048) is None


def test_gap_containing_another_valid_png_is_not_spliced_in(tmp_path: Path) -> None:
    """If the gap between frag1 and frag2 of PNG_A holds a complete valid PNG_B,
    neither carve_png_bifragment_gap, carve_bifragment_gap, nor reassemble() may
    splice PNG_B's bytes into PNG_A.
    """
    png_a = _make_valid_png(width=64, height=64, seed=101)
    png_b = _make_valid_png(width=32, height=32, seed=202)
    assert validate_png_bytes(png_b)

    img = tmp_path / "gap_has_another_png.img"
    png_a, f1_off, _gap_off, f2_off = _build_bifragmented_fat16_image(
        img, png_b, png_bytes=png_a, frag1_len=4096
    )
    footer_off = f2_off + (len(png_a) - 4096)

    # 1. Direct PNG BGC skips PNG_B in the gap and recovers PNG_A byte-exact.
    carved = carve_png_bifragment_gap(str(img), f1_off, footer_off, cluster_size=2048)
    assert carved is not None
    assert hashlib.sha256(carved).hexdigest() == hashlib.sha256(png_a).hexdigest()

    # 2. Legacy carve_bifragment_gap finds PNG_A's outer IEND and skips PNG_B.
    carved_legacy = carve_bifragment_gap(str(img), f1_off, footer_off - f1_off, PNG_HEADER, PNG_FOOTER)
    assert carved_legacy is not None
    assert hashlib.sha256(carved_legacy).hexdigest() == hashlib.sha256(png_a).hexdigest()

    # 3. reassemble(..., attempt_gap_carving=True) does not splice PNG_B into PNG_A.
    out = tmp_path / "reassembled.png"
    reassemble(
        str(img),
        [ByteRun(f1_off, 4096), ByteRun(f2_off, len(png_a) - 4096)],
        str(out),
        attempt_gap_carving=True,
        file_sig=PNG_HEADER,
    )
    assert hashlib.sha256(out.read_bytes()).hexdigest() == hashlib.sha256(png_a).hexdigest()


def test_carve_png_bifragment_gap_respects_bounds(tmp_path: Path) -> None:
    img = tmp_path / "bounds.img"
    gap = b"GAP_" * 2048  # 8192 bytes (4 clusters of 2048)
    png, f1_off, _gap_off, f2_off = _build_bifragmented_fat16_image(img, gap)
    footer_off = f2_off + (len(png) - 4096)

    # max_gap_bytes smaller than actual 8192-byte gap -> None
    assert carve_png_bifragment_gap(str(img), f1_off, footer_off, cluster_size=2048, max_gap_bytes=4096) is None
    # max_span_bytes smaller than span -> None
    assert carve_png_bifragment_gap(str(img), f1_off, footer_off, cluster_size=2048, max_span_bytes=8192) is None
    # max_candidates smaller than search needs -> None
    assert carve_png_bifragment_gap(str(img), f1_off, footer_off, cluster_size=2048, max_candidates=1) is None
    # Non-PNG or missing end_sig in carve_bifragment_gap -> None
    assert carve_bifragment_gap(str(img), f1_off, footer_off - f1_off, PNG_HEADER, None) is None
    assert carve_bifragment_gap(str(img), f1_off, footer_off - f1_off, b"%PDF-", b"%%EOF") is None


def test_validate_png_bytes_rejects_corrupt_crc_and_trailing_bytes() -> None:
    png = bytearray(_make_valid_png(width=32, height=32, seed=5))
    assert validate_png_bytes(bytes(png))
    # Trailing byte after IEND
    assert not validate_png_bytes(bytes(png) + b"\x00")
    # Flip 1 bit in IDAT payload (CRC mismatch)
    bad = bytearray(png)
    bad[50] ^= 0x01
    assert not validate_png_bytes(bytes(bad))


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
