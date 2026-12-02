"""Integration check: PhotoRec 7.2 behavior on a real bifragmented PDF in FAT16."""
from __future__ import annotations

import hashlib
import struct
from pathlib import Path

import pytest

from app.core.recovery.photorec_engine import PhotoRecEngine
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

pytestmark = pytest.mark.skipif(
    not PhotoRecEngine().is_available(),
    reason="photorec is required for integration bifragment test",
)


def test_photorec_emits_single_run_on_bifragmented_pdf(tmp_path: Path) -> None:
    body = b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n" + b"% pad " + b"X" * 3500 + b"\n"
    pdf = b"%PDF-1.4\n" + body + b"trailer\n<< /Root 1 0 R >>\n%%EOF\n"
    frag1 = pdf[:2048]
    frag2 = pdf[2048:]
    gap = b"UNRELATED_GAP_BYTES_" * 205
    gap = gap[:4096]

    size_bytes = 16 * 1024 * 1024
    total_sectors, spc, spc_fat, first_data = _fat16_geometry(size_bytes)
    fat = bytearray(spc_fat * SECTOR)
    struct.pack_into("<HH", fat, 0, 0xFFF8, 0xFFFF)
    root = bytearray(ROOT_DIR_SECTORS * SECTOR)
    struct.pack_into("<HH", fat, 3 * 2, 4, 0xFFFF)
    root[0:32] = _dir_entry("GAP.BIN", 3, len(gap))
    entry = _dir_entry("FRAG.PDF", 2, len(pdf))
    entry[0] = DELETED_MARKER
    root[32:64] = entry

    def cluster_off(c: int) -> int:
        return (first_data + (c - 2) * spc) * SECTOR

    img = tmp_path / "bifrag_pdf.img"
    with open(img, "wb") as f:
        f.truncate(size_bytes)
        f.seek(0)
        f.write(_boot_sector("TESTVOL", total_sectors=total_sectors, sectors_per_cluster=spc, sectors_per_fat=spc_fat))
        for copy in range(NUM_FATS):
            f.seek(RESERVED_SECTORS * SECTOR + copy * spc_fat * SECTOR)
            f.write(fat)
        f.seek((RESERVED_SECTORS + NUM_FATS * spc_fat) * SECTOR)
        f.write(root)
        f.seek(cluster_off(2))
        f.write(frag1)
        f.seek(cluster_off(3))
        f.write(gap)
        f.seek(cluster_off(5))
        f.write(frag2)

    cands = PhotoRecEngine().scan(str(img), str(tmp_path / "out"))

    pdf_cands = [c for c in cands if c.suggested_name.endswith(".pdf")]
    assert len(pdf_cands) == 1
    # PhotoRec carves frag1 + gap + frag2 as one contiguous <byte_run> (is_fragmented=False),
    # so PhotoRecEngine's `if fragmented and parsed_runs:` branch never runs and SHA-256 does not match.
    assert pdf_cands[0].is_fragmented is False
    recovered_sha = hashlib.sha256(Path(pdf_cands[0].recovered_path).read_bytes()).hexdigest()
    assert recovered_sha != hashlib.sha256(pdf).hexdigest()
