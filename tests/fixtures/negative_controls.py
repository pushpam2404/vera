"""Pure-Python negative-control disk image builders for verification experiments.

Modelled on `tests/fixtures/fat_image.py` (16 MiB raw disk images, no OS tools).
Each builder produces a deterministic image representing an incomplete, faked, or
metadata-leaking wipe so the three verification methods (sampled entropy, exact
keystream comparison, and recovery-engine scan) can be compared side-by-side.
"""
from __future__ import annotations

import base64
import hashlib
import os
import random
import zlib
from dataclasses import dataclass
from pathlib import Path

from app.core.erasure.keystream import current_algorithm, keystream_with_algorithm
from tests.fixtures.fat_image import (
    FIRST_DATA_SECTOR,
    SECTOR,
    TOTAL_SECTORS,
    make_fat16_image_with_deleted_file,
)

DEFAULT_IMAGE_SIZE = TOTAL_SECTORS * SECTOR  # 16 MiB (4096 blocks of 4 KiB)
DEFAULT_BLOCK_SIZE = 4096
DEFAULT_WIPE_SEED = b"vera-experiment-wipe-seed-0001"
DEFAULT_ENC_SEED = b"vera-foreign-aes-ctr-key--0002"
_STREAM_CHUNK = 4 * 1024 * 1024  # 4 MiB streaming write buffer


def _write_keystream_range(
    f,
    seed: bytes,
    start_offset: int,
    total_length: int,
    *,
    algorithm: str | None = None,
) -> str:
    """Stream deterministic keystream bytes to `f` starting at `start_offset`."""
    algo = algorithm or current_algorithm()
    written = 0
    f.seek(start_offset)
    while written < total_length:
        chunk_len = min(_STREAM_CHUNK, total_length - written)
        chunk, algo = keystream_with_algorithm(
            seed, start_offset + written, chunk_len, algorithm=algo
        )
        f.write(chunk)
        written += chunk_len
    return algo


@dataclass(frozen=True)
class NegativeControlFixture:
    name: str
    description: str
    image_path: str
    size_bytes: int
    block_size: int
    wipe_seed: bytes
    keystream_algorithm: str
    surviving_fraction: float
    dirty_blocks: int
    planted_sha256: str | None = None
    planted_type: str | None = None


def build_minimal_pdf(message: bytes = b"VERA FORENSIC RESIDUE") -> bytes:
    """Return a minimal valid single-page PDF 1.4 (< 512 bytes) for carving tests."""
    objects = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R >>\nendobj\n",
    ]
    stream = b"BT /F1 12 Tf 72 720 Td (" + message + b") Tj ET\n"
    objects.append(
        f"4 0 obj\n<< /Length {len(stream)} >>\nstream\n".encode("ascii")
        + stream
        + b"endstream\nendobj\n"
    )
    out = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = []
    for obj in objects:
        offsets.append(len(out))
        out.extend(obj)
    xref_off = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    out.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_off}\n%%EOF\n".encode("ascii")
    )
    return bytes(out)


def _write_bytes(path: str, data: bytes) -> Path:
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data)
    return out


def make_positive_control_image(
    image_path: str,
    *,
    size_bytes: int = DEFAULT_IMAGE_SIZE,
    wipe_seed: bytes = DEFAULT_WIPE_SEED,
    block_size: int = DEFAULT_BLOCK_SIZE,
) -> NegativeControlFixture:
    """Unwiped FAT16 image containing a deleted PDF (both pytsk3 and PhotoRec detect)."""
    pdf = build_minimal_pdf(b"VERA POSITIVE CONTROL")
    res = make_fat16_image_with_deleted_file(
        image_path,
        deleted_content=pdf,
        deleted_name="SECRET1.PDF",
        kept_content=b"Keep me on disk.\n",
        kept_name="KEEPME.TXT",
        size_bytes=size_bytes,
    )
    algo = current_algorithm()
    total_blocks = size_bytes // block_size
    return NegativeControlFixture(
        name="positive_control_unwiped",
        description="Unwiped FAT16 volume with a deleted PDF file (positive control).",
        image_path=res.image_path,
        size_bytes=size_bytes,
        block_size=block_size,
        wipe_seed=wipe_seed,
        keystream_algorithm=algo,
        surviving_fraction=1.0,
        dirty_blocks=total_blocks,
        planted_sha256=res.deleted_file_sha256,
        planted_type="fat16_deleted_pdf",
    )


def make_clean_wiped_image(
    image_path: str,
    *,
    size_bytes: int = DEFAULT_IMAGE_SIZE,
    block_size: int = DEFAULT_BLOCK_SIZE,
    wipe_seed: bytes = DEFAULT_WIPE_SEED,
    algorithm: str | None = None,
) -> NegativeControlFixture:
    """Image completely overwritten with the expected seeded keystream (non-sparse)."""
    out = Path(image_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "wb") as f:
        algo = _write_keystream_range(f, wipe_seed, 0, size_bytes, algorithm=algorithm)
    return NegativeControlFixture(
        name="clean_control_wiped",
        description="100% overwritten with the recorded wipe keystream (clean control).",
        image_path=str(out),
        size_bytes=size_bytes,
        block_size=block_size,
        wipe_seed=wipe_seed,
        keystream_algorithm=algo,
        surviving_fraction=0.0,
        dirty_blocks=0,
        planted_sha256=None,
        planted_type=None,
    )


def make_encrypted_residue_image(
    image_path: str,
    *,
    size_bytes: int = DEFAULT_IMAGE_SIZE,
    block_size: int = DEFAULT_BLOCK_SIZE,
    wipe_seed: bytes = DEFAULT_WIPE_SEED,
    encryption_seed: bytes = DEFAULT_ENC_SEED,
    algorithm: str | None = None,
) -> NegativeControlFixture:
    """Case 1: Image filled with foreign AES-CTR ciphertext (never wiped, non-sparse).

    Shannon entropy is ~7.95+ bits/byte across every 4 KiB block, so entropy-only
    sampling passes it as a random-fill wipe while exact keystream check rejects it.
    """
    if wipe_seed == encryption_seed:
        raise ValueError("encryption_seed must differ from wipe_seed")
    expected_algo = algorithm or current_algorithm()
    out = Path(image_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "wb") as f:
        try:
            _write_keystream_range(f, encryption_seed, 0, size_bytes, algorithm="aes-ctr")
        except RuntimeError:
            written = 0
            while written < size_bytes:
                chunk_len = min(_STREAM_CHUNK, size_bytes - written)
                f.write(os.urandom(chunk_len))
                written += chunk_len
    total_blocks = size_bytes // block_size
    return NegativeControlFixture(
        name="encrypted_residue",
        description="Unwiped foreign AES-CTR ciphertext (entropy ~8.0, never wiped).",
        image_path=str(out),
        size_bytes=size_bytes,
        block_size=block_size,
        wipe_seed=wipe_seed,
        keystream_algorithm=expected_algo,
        surviving_fraction=1.0,
        dirty_blocks=total_blocks,
        planted_sha256=None,
        planted_type="ciphertext",
    )


def make_compressed_survivor_image(
    image_path: str,
    surviving_fraction: float = 0.01,
    *,
    size_bytes: int = DEFAULT_IMAGE_SIZE,
    block_size: int = DEFAULT_BLOCK_SIZE,
    wipe_seed: bytes = DEFAULT_WIPE_SEED,
) -> NegativeControlFixture:
    """Partial wipe whose leftover is the middle of a zlib stream: high entropy, no file header."""
    total_blocks = size_bytes // block_size
    dirty = max(1, round(total_blocks * surviving_fraction))
    wiped_bytes = (total_blocks - dirty) * block_size
    needed = size_bytes - wiped_bytes
    header = 64 * 1024  # skipped, so no carver sees the start of the stream
    rng = random.Random(1)
    squeeze = zlib.compressobj(6)
    stream = bytearray()
    while len(stream) < header + needed:
        stream += squeeze.compress(base64.b64encode(rng.randbytes(1024 * 1024)))
    survivor = bytes(stream[header : header + needed])

    out = Path(image_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "wb") as f:
        algo = _write_keystream_range(f, wipe_seed, 0, wiped_bytes, algorithm=None)
        f.write(survivor)
    return NegativeControlFixture(
        name="compressed_survivor",
        description=f"Last {dirty} blocks hold mid-stream zlib data; the rest is wiped.",
        image_path=str(out),
        size_bytes=size_bytes,
        block_size=block_size,
        wipe_seed=wipe_seed,
        keystream_algorithm=algo,
        surviving_fraction=dirty / total_blocks,
        dirty_blocks=dirty,
        planted_sha256=hashlib.sha256(survivor).hexdigest(),
        planted_type="zlib",
    )


def make_partial_wipe_image(
    image_path: str,
    surviving_fraction: float,
    *,
    size_bytes: int = DEFAULT_IMAGE_SIZE,
    block_size: int = DEFAULT_BLOCK_SIZE,
    wipe_seed: bytes = DEFAULT_WIPE_SEED,
    algorithm: str | None = None,
    name: str | None = None,
) -> NegativeControlFixture:
    """Case 2: First `(1 - surviving_fraction)` wiped (real bytes); tail holds a planted PDF."""
    if not (0.0 < surviving_fraction < 1.0):
        raise ValueError(f"surviving_fraction must be in (0, 1), got {surviving_fraction!r}")

    total_blocks = size_bytes // block_size
    surviving_blocks = max(1, round(total_blocks * surviving_fraction))
    wiped_blocks = total_blocks - surviving_blocks
    wiped_bytes = wiped_blocks * block_size

    pdf = build_minimal_pdf(f"VERA PARTIAL WIPE SURVIVOR f={surviving_fraction}".encode("ascii"))
    if len(pdf) > size_bytes - wiped_bytes:
        raise ValueError("surviving tail is smaller than the planted PDF fixture")

    out = Path(image_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "wb") as f:
        algo = _write_keystream_range(f, wipe_seed, 0, wiped_bytes, algorithm=algorithm)
        f.write(pdf)
        # Unwiped trailing bytes after the PDF are zero-filled (sparse 0x00, never wiped).
        f.truncate(size_bytes)

    actual_fraction = surviving_blocks / total_blocks
    label = name or f"partial_wipe_{surviving_fraction * 100:g}pct"
    return NegativeControlFixture(
        name=label,
        description=(
            f"First {(1.0 - actual_fraction) * 100:.2f}% wiped with keystream; "
            f"last {actual_fraction * 100:.2f}% ({surviving_blocks} blocks) holds planted PDF."
        ),
        image_path=str(out),
        size_bytes=size_bytes,
        block_size=block_size,
        wipe_seed=wipe_seed,
        keystream_algorithm=algo,
        surviving_fraction=actual_fraction,
        dirty_blocks=surviving_blocks,
        planted_sha256=hashlib.sha256(pdf).hexdigest(),
        planted_type="pdf",
    )


def make_tail_only_survivor_image(
    image_path: str,
    *,
    tail_blocks: int = 2,
    size_bytes: int = DEFAULT_IMAGE_SIZE,
    block_size: int = DEFAULT_BLOCK_SIZE,
    wipe_seed: bytes = DEFAULT_WIPE_SEED,
    algorithm: str | None = None,
) -> NegativeControlFixture:
    """Case 3: Everything wiped (real bytes) except the last `tail_blocks` blocks (default 8 KiB)."""
    total_blocks = size_bytes // block_size
    if not (1 <= tail_blocks < total_blocks):
        raise ValueError(f"tail_blocks must be in [1, {total_blocks - 1}], got {tail_blocks}")

    wiped_blocks = total_blocks - tail_blocks
    wiped_bytes = wiped_blocks * block_size
    pdf = build_minimal_pdf(b"VERA TAIL-ONLY SURVIVOR")

    out = Path(image_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "wb") as f:
        algo = _write_keystream_range(f, wipe_seed, 0, wiped_bytes, algorithm=algorithm)
        f.write(pdf)
        f.truncate(size_bytes)

    return NegativeControlFixture(
        name="tail_only_survivor",
        description=(
            f"All but last {tail_blocks} blocks ({tail_blocks * block_size} bytes) wiped; "
            "planted PDF sits at the tail."
        ),
        image_path=str(out),
        size_bytes=size_bytes,
        block_size=block_size,
        wipe_seed=wipe_seed,
        keystream_algorithm=algo,
        surviving_fraction=tail_blocks / total_blocks,
        dirty_blocks=tail_blocks,
        planted_sha256=hashlib.sha256(pdf).hexdigest(),
        planted_type="pdf",
    )


def make_metadata_only_survivor_image(
    image_path: str,
    *,
    size_bytes: int = DEFAULT_IMAGE_SIZE,
    block_size: int = DEFAULT_BLOCK_SIZE,
    wipe_seed: bytes = DEFAULT_WIPE_SEED,
    algorithm: str | None = None,
) -> NegativeControlFixture:
    """Case 4: Data clusters wiped with real keystream; FAT16 boot/FAT/root metadata intact."""
    pdf = build_minimal_pdf(b"VERA METADATA-ONLY SURVIVOR")
    res = make_fat16_image_with_deleted_file(
        image_path,
        deleted_content=pdf,
        deleted_name="SECRET1.PDF",
        kept_content=b"Keep me on disk.\n",
        kept_name="KEEPME.TXT",
        size_bytes=size_bytes,
    )
    img_path = Path(res.image_path)
    data_offset = res.data_offset_bytes
    with open(img_path, "r+b") as f:
        algo = _write_keystream_range(
            f, wipe_seed, data_offset, size_bytes - data_offset, algorithm=algorithm
        )

    dirty_blocks = (data_offset + block_size - 1) // block_size
    total_blocks = size_bytes // block_size
    return NegativeControlFixture(
        name="metadata_only_survivor",
        description=(
            "FAT16 data clusters wiped with keystream; boot/FAT/root directory "
            f"metadata ({data_offset} bytes, {dirty_blocks} blocks) left intact."
        ),
        image_path=str(img_path),
        size_bytes=size_bytes,
        block_size=block_size,
        wipe_seed=wipe_seed,
        keystream_algorithm=algo,
        surviving_fraction=dirty_blocks / total_blocks,
        dirty_blocks=dirty_blocks,
        planted_sha256=res.deleted_file_sha256,
        planted_type="fat16_metadata_only",
    )
