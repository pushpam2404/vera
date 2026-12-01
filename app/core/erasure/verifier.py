"""Post-wipe verification: sample (or full) sector read-back + exact/pattern check.

Never claims success without actually reading data back — see the plan's
verification requirement that a wipe must be able to FAIL visibly.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import BinaryIO

from app.config.constants import (
    CHUNK_SIZE,
    VERIFY_SAMPLE_FRACTION,
    VERIFY_SAMPLE_MAX_BLOCKS,
    VERIFY_SAMPLE_MIN_BLOCKS,
)
from app.core.erasure.keystream import current_algorithm, keystream_with_algorithm
from app.core.erasure.standards.base import FillMode
from app.utils.entropy import is_constant_fill, looks_random, shannon_entropy


@dataclass
class SampleResult:
    offset: int
    passed: bool
    entropy: float


@dataclass
class VerificationResult:
    ok: bool
    fill_mode: FillMode
    samples_checked: int
    failures: list[SampleResult] = field(default_factory=list)
    offsets_checked: list[int] = field(default_factory=list)
    seed_hex: str | None = None
    keystream_algorithm: str | None = None
    verification_mode: str = "constant"  # "constant" | "exact" | "entropy" | "unavailable"
    error: str | None = None


def _sample_offsets(
    total_size: int,
    block_size: int,
    *,
    rng: random.Random | None = None,
    fraction: float | None = None,
) -> list[int]:
    if total_size <= 0:
        return []
    num_blocks = max(1, (total_size + block_size - 1) // block_size)
    if fraction is not None and fraction >= 1.0:
        return [i * block_size for i in range(num_blocks)]
    if fraction is not None:
        sample_count = max(1, min(num_blocks, int(num_blocks * max(0.0, fraction))))
    else:
        sample_count = min(
            VERIFY_SAMPLE_MAX_BLOCKS,
            max(VERIFY_SAMPLE_MIN_BLOCKS, int(num_blocks * VERIFY_SAMPLE_FRACTION)),
        )
        sample_count = min(sample_count, num_blocks)
    sampler = rng if rng is not None else random
    block_indices = sampler.sample(range(num_blocks), sample_count)
    return sorted(i * block_size for i in block_indices)


def verify_pass(
    file_obj: BinaryIO,
    total_size: int,
    fill: FillMode,
    block_size: int = CHUNK_SIZE,
    *,
    seed: bytes | None = None,
    expected_algorithm: str | None = None,
    rng: random.Random | None = None,
    verify_fraction: float | None = None,
) -> VerificationResult:
    offsets = _sample_offsets(total_size, block_size, rng=rng, fraction=verify_fraction)
    seed_hex = seed.hex() if (fill == "random" and seed is not None) else None

    if fill in ("zero", "ones"):
        verification_mode = "constant"
        used_algo: str | None = None
    elif seed is not None:
        verification_mode = "exact"
        used_algo = expected_algorithm or current_algorithm()
    else:
        verification_mode = "entropy"
        used_algo = None

    failures: list[SampleResult] = []
    for offset in offsets:
        file_obj.seek(offset)
        length = min(block_size, total_size - offset)
        data = file_obj.read(length)
        entropy = shannon_entropy(data)

        if len(data) != length:
            failures.append(SampleResult(offset=offset, passed=False, entropy=entropy))
            continue

        if fill == "zero":
            passed = is_constant_fill(data, 0x00)
        elif fill == "ones":
            passed = is_constant_fill(data, 0xFF)
        else:  # random
            if seed is not None:
                try:
                    expected, used_algo = keystream_with_algorithm(
                        seed, offset, length, algorithm=expected_algorithm
                    )
                except RuntimeError as exc:
                    return VerificationResult(
                        ok=False,
                        fill_mode=fill,
                        samples_checked=0,
                        failures=failures,
                        offsets_checked=offsets,
                        seed_hex=seed_hex,
                        keystream_algorithm=expected_algorithm,
                        verification_mode="unavailable",
                        error=str(exc),
                    )
                passed = data == expected
            else:
                passed = looks_random(data)

        if not passed:
            failures.append(SampleResult(offset=offset, passed=False, entropy=entropy))

    return VerificationResult(
        ok=not failures,
        fill_mode=fill,
        samples_checked=len(offsets),
        failures=failures,
        offsets_checked=offsets,
        seed_hex=seed_hex,
        keystream_algorithm=used_algo,
        verification_mode=verification_mode,
    )
