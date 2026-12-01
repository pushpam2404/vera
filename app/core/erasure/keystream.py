"""Deterministic pseudorandom fill for verifiable random-pass erasure.

A random pass written from os.urandom can only be verified statistically, and
high-entropy leftovers (an encrypted volume) pass that test without having been
overwritten. A keystream generated from a recorded seed can be verified by
exact byte comparison instead.

Degrades gracefully if `cryptography` is unavailable: falls back to a SHA-256
counter-mode stream, which is slower but equally deterministic. Because the two
backends emit different streams, callers must record which algorithm was used.
"""
from __future__ import annotations

import hashlib
import struct


def current_algorithm() -> str:
    """Return the keystream algorithm active in this environment."""
    try:
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes  # noqa: F401

        return "aes-ctr"
    except ImportError:
        return "sha256-ctr"


def keystream_with_algorithm(
    seed: bytes,
    offset: int,
    length: int,
    *,
    algorithm: str | None = None,
) -> tuple[bytes, str]:
    """Return `(data, algorithm_used)` for `seed`, starting at byte `offset`."""
    if length <= 0:
        return b"", algorithm or current_algorithm()
    if not seed:
        raise ValueError("keystream seed must not be empty")

    # Normalize arbitrary seed lengths to 32 bytes while keeping 32-byte seeds verbatim.
    key = seed[:32] if len(seed) >= 32 else hashlib.sha256(seed).digest()

    use_algo = algorithm
    if use_algo is None:
        use_algo = current_algorithm()

    if use_algo == "aes-ctr":
        try:
            from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
        except ImportError as exc:
            raise RuntimeError(
                "verification unavailable: wipe used aes-ctr, this machine has sha256-ctr"
            ) from exc

        block = 16
        start_block, lead = divmod(offset, block)
        nonce = key[:8] + struct.pack(">Q", start_block)
        cipher = Cipher(algorithms.AES(key), modes.CTR(nonce))
        enc = cipher.encryptor()
        raw = enc.update(b"\x00" * (lead + length)) + enc.finalize()
        return raw[lead : lead + length], "aes-ctr"

    if use_algo == "sha256-ctr":
        out = bytearray()
        counter, lead = divmod(offset, 32)
        while len(out) < lead + length:
            out += hashlib.sha256(key + struct.pack(">Q", counter)).digest()
            counter += 1
        return bytes(out[lead : lead + length]), "sha256-ctr"

    raise ValueError(f"unknown keystream algorithm: {use_algo!r}")


def keystream_blocks(seed: bytes, offset: int, length: int) -> bytes:
    """Return `length` bytes of the deterministic stream for `seed` at `offset`."""
    data, _ = keystream_with_algorithm(seed, offset, length)
    return data
