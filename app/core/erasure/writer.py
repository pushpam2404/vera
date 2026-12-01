"""Low-level chunked overwrite I/O, shared by the drive and file erasers."""
from __future__ import annotations

import os
from typing import BinaryIO, Callable

from app.config.constants import CHUNK_SIZE
from app.core.erasure.keystream import keystream_with_algorithm
from app.core.erasure.standards.base import FillMode

ProgressCallback = Callable[[int, int], None]  # (bytes_written, total_bytes)


def _fill_chunk(fill: FillMode, size: int) -> bytes:
    if fill == "zero":
        return b"\x00" * size
    if fill == "ones":
        return b"\xff" * size
    if fill == "random":
        return os.urandom(size)
    raise ValueError(f"unknown fill mode: {fill!r}")


def write_pass(
    file_obj: BinaryIO,
    total_size: int,
    fill: FillMode,
    chunk_size: int = CHUNK_SIZE,
    progress_cb: ProgressCallback | None = None,
    *,
    seed: bytes | None = None,
) -> str | None:
    """Overwrites `total_size` bytes starting at the current position of file_obj
    (caller is responsible for seeking to the right offset first).

    When `fill == "random"` and `seed` is provided, writes a deterministic
    keystream from `seed` and returns the keystream algorithm identifier
    ("aes-ctr" or "sha256-ctr") so verify_pass() can verify exact bytes.
    """
    written = 0
    used_algorithm: str | None = None
    while written < total_size:
        this_chunk = min(chunk_size, total_size - written)
        if fill == "random" and seed is not None:
            chunk_bytes, used_algorithm = keystream_with_algorithm(seed, written, this_chunk)
        else:
            chunk_bytes = _fill_chunk(fill, this_chunk)
        data = memoryview(chunk_bytes)
        # Unbuffered raw handles (used for physical drives on Windows) may
        # accept fewer bytes than offered; keep writing until the chunk is done.
        while data:
            count = file_obj.write(data)
            if count is None:  # non-blocking stream would-block; not expected for files/devices
                count = 0
            if count <= 0 and len(data):
                raise OSError("device accepted no bytes during overwrite")
            data = data[count:]
        written += this_chunk
        if progress_cb is not None:
            progress_cb(written, total_size)
    file_obj.flush()
    os.fsync(file_obj.fileno())
    return used_algorithm
