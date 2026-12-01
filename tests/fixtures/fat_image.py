"""Pure-Python FAT16 disk image builder with a deleted file — no OS tools.

The macOS fixture (make_test_image.py) uses hdiutil/diskutil, so the
recovery tests could only run on macOS. This builder writes the FAT16
structures directly, so the same recovery test runs on Windows and Linux
(and in CI). It mimics what a FAT driver does on delete: the first byte of
the directory entry becomes 0xE5 and the file's cluster chain is freed in
the FAT, but the data clusters themselves are left untouched.

Layout (superfloppy, no partition table):
  sector 0          boot sector / BPB
  sectors 1..32     FAT #1
  sectors 33..64    FAT #2
  sectors 65..96    root directory (512 entries)
  sector 97..       data area, clusters of 4 sectors (2 KiB)
"""
from __future__ import annotations

import hashlib
import struct
from dataclasses import dataclass
from pathlib import Path

SECTOR = 512
SECTORS_PER_CLUSTER = 4
CLUSTER = SECTOR * SECTORS_PER_CLUSTER
RESERVED_SECTORS = 1
NUM_FATS = 2
ROOT_ENTRIES = 512
TOTAL_SECTORS = 32768  # 16 MiB
SECTORS_PER_FAT = 32
ROOT_DIR_SECTORS = (ROOT_ENTRIES * 32 + SECTOR - 1) // SECTOR
FIRST_DATA_SECTOR = RESERVED_SECTORS + NUM_FATS * SECTORS_PER_FAT + ROOT_DIR_SECTORS
DELETED_MARKER = 0xE5


@dataclass
class FatImageResult:
    image_path: str
    deleted_file_name: str
    deleted_file_original_content: bytes
    kept_file_name: str
    deleted_file_sha256: str = ""
    data_offset_bytes: int = FIRST_DATA_SECTOR * SECTOR


def _fat16_geometry(size_bytes: int) -> tuple[int, int, int, int]:
    """Return `(total_sectors, sectors_per_cluster, sectors_per_fat, first_data_sector)`."""
    if size_bytes <= 0 or size_bytes % SECTOR != 0:
        raise ValueError(f"FAT16 image size must be a positive multiple of {SECTOR}, got {size_bytes}")
    total_sectors = size_bytes // SECTOR
    if total_sectors == TOTAL_SECTORS:
        return total_sectors, SECTORS_PER_CLUSTER, SECTORS_PER_FAT, FIRST_DATA_SECTOR
    if total_sectors <= 16 * 1024 * 1024 // SECTOR:
        spc = 4
    elif total_sectors <= 512 * 1024 * 1024 // SECTOR:
        spc = 32
    else:
        spc = 64

    spc_fat = max(32, ((total_sectors // spc) * 2 + SECTOR - 1) // SECTOR)
    while True:
        first_data = RESERVED_SECTORS + NUM_FATS * spc_fat + ROOT_DIR_SECTORS
        data_clusters = (total_sectors - first_data) // spc
        if data_clusters <= 65524:
            break
        spc_fat += 32
    if data_clusters < 4085:
        raise ValueError(f"size_bytes={size_bytes} too small for FAT16 ({data_clusters} clusters)")
    return total_sectors, spc, spc_fat, first_data


def _boot_sector(
    label: str,
    *,
    total_sectors: int = TOTAL_SECTORS,
    sectors_per_cluster: int = SECTORS_PER_CLUSTER,
    sectors_per_fat: int = SECTORS_PER_FAT,
) -> bytes:
    t16 = total_sectors if total_sectors < 65536 else 0
    t32 = 0 if total_sectors < 65536 else total_sectors
    bpb = struct.pack(
        "<3s8sHBHBHHBHHHII",
        b"\xEB\x3C\x90",
        b"MSWIN4.1",
        SECTOR,
        sectors_per_cluster,
        RESERVED_SECTORS,
        NUM_FATS,
        ROOT_ENTRIES,
        t16,
        0xF8,
        sectors_per_fat,
        32,  # sectors per track
        2,  # heads
        0,  # hidden sectors
        t32,
    )
    ebpb = struct.pack(
        "<BBBI11s8s",
        0x80,
        0,
        0x29,
        0x1234ABCD,
        label.upper().ljust(11)[:11].encode("ascii"),
        b"FAT16   ",
    )
    sector = bytearray(SECTOR)
    sector[: len(bpb)] = bpb
    sector[len(bpb) : len(bpb) + len(ebpb)] = ebpb
    sector[510:512] = b"\x55\xAA"
    return bytes(sector)


def _short_name(name: str) -> bytes:
    stem, _, ext = name.upper().partition(".")
    if not (1 <= len(stem) <= 8 and len(ext) <= 3):
        raise ValueError(f"fixture only supports 8.3 names, got {name!r}")
    return stem.ljust(8).encode("ascii") + ext.ljust(3).encode("ascii")


def _dir_entry(name: str, start_cluster: int, size: int) -> bytearray:
    entry = bytearray(32)
    entry[0:11] = _short_name(name)
    entry[11] = 0x20  # archive attribute
    # 12:00:00 on 2026-01-01 for created/modified; exact values don't matter for recovery.
    fat_time = (12 << 11)
    fat_date = ((2026 - 1980) << 9) | (1 << 5) | 1
    struct.pack_into("<HH", entry, 14, fat_time, fat_date)
    struct.pack_into("<H", entry, 18, fat_date)
    struct.pack_into("<HH", entry, 22, fat_time, fat_date)
    struct.pack_into("<H", entry, 26, start_cluster)
    struct.pack_into("<I", entry, 28, size)
    return entry


def make_fat16_image_with_deleted_file(
    image_path: str,
    deleted_content: bytes = b"hello forensic world, this text should be recoverable.\n" * 40,
    kept_content: bytes = b"this file is kept and should still be listed normally.\n",
    deleted_name: str = "DELETEME.TXT",
    kept_name: str = "KEEPME.TXT",
    *,
    size_bytes: int = TOTAL_SECTORS * SECTOR,
) -> FatImageResult:
    total_sectors, spc, spc_fat, first_data = _fat16_geometry(size_bytes)
    cluster_bytes = SECTOR * spc

    fat = bytearray(spc_fat * SECTOR)
    struct.pack_into("<HH", fat, 0, 0xFFF8, 0xFFFF)

    root = bytearray(ROOT_DIR_SECTORS * SECTOR)
    next_cluster = 2
    cluster_writes: list[tuple[int, bytes]] = []

    def add_file(slot: int, name: str, data: bytes, deleted: bool) -> None:
        nonlocal next_cluster
        clusters = max(1, (len(data) + cluster_bytes - 1) // cluster_bytes)
        start = next_cluster
        for i in range(clusters):
            cluster = start + i
            offset = (first_data + (cluster - 2) * spc) * SECTOR
            chunk = data[i * cluster_bytes : (i + 1) * cluster_bytes]
            if chunk:
                cluster_writes.append((offset, chunk))
            if not deleted:
                value = 0xFFFF if i == clusters - 1 else cluster + 1
                struct.pack_into("<H", fat, cluster * 2, value)
        entry = _dir_entry(name, start, len(data))
        if deleted:
            entry[0] = DELETED_MARKER  # what a FAT driver does on delete; FAT chain stays free
        root[slot * 32 : slot * 32 + 32] = entry
        next_cluster += clusters

    add_file(0, deleted_name, deleted_content, deleted=True)
    add_file(1, kept_name, kept_content, deleted=False)

    boot = _boot_sector(
        "TESTVOL",
        total_sectors=total_sectors,
        sectors_per_cluster=spc,
        sectors_per_fat=spc_fat,
    )

    path = Path(image_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f:
        # Unallocated trailing sectors are legitimately zero-filled (unwiped).
        f.truncate(total_sectors * SECTOR)
        f.seek(0)
        f.write(boot)
        fat_start = RESERVED_SECTORS * SECTOR
        for copy in range(NUM_FATS):
            f.seek(fat_start + copy * spc_fat * SECTOR)
            f.write(fat)
        root_offset = (RESERVED_SECTORS + NUM_FATS * spc_fat) * SECTOR
        f.seek(root_offset)
        f.write(root)
        for offset, chunk in cluster_writes:
            f.seek(offset)
            f.write(chunk)

    return FatImageResult(
        image_path=str(path),
        deleted_file_name=deleted_name,
        deleted_file_original_content=deleted_content,
        kept_file_name=kept_name,
        deleted_file_sha256=hashlib.sha256(deleted_content).hexdigest(),
        data_offset_bytes=first_data * SECTOR,
    )
