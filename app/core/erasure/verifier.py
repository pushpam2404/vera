"""Post-wipe verification: sample (or full) sector read-back + exact/pattern check.

Never claims success without actually reading data back — see the plan's
verification requirement that a wipe must be able to FAIL visibly.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from typing import BinaryIO, Callable

from app.config.constants import (
    CHUNK_SIZE,
    VERIFY_DEFAULT_CONFIDENCE,
    VERIFY_DEFAULT_TARGET_BOUND,
    VERIFY_POLICY_CAPACITY_AWARE,
    VERIFY_POLICY_FULL,
    VERIFY_POLICY_LEGACY_CAPPED,
    VERIFY_POLICY_PROPORTIONAL,
    VERIFY_POLICY_TARGET_BOUND,
    VERIFY_SAMPLE_FRACTION,
    VERIFY_SAMPLE_KNEE_BLOCKS,
    VERIFY_SAMPLE_MAX_BLOCKS,
    VERIFY_SAMPLE_MIN_BLOCKS,
)
from app.core.erasure.coverage import compute_coverage_bound, required_samples_for_bound
from app.core.erasure.keystream import current_algorithm, keystream_with_algorithm
from app.core.erasure.standards.base import FillMode
from app.utils.entropy import DEFAULT_MIN_ENTROPY, is_constant_fill, shannon_entropy

ProgressCallback = Callable[[int, int], None]  # (checked_blocks, total_blocks_to_check)


@dataclass
class SampleResult:
    offset: int
    passed: bool
    entropy: float | None = None


@dataclass(frozen=True)
class SamplingPlan:
    policy: str
    total_blocks: int
    sample_count: int
    target_upper_bound: float | None
    confidence: float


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
    total_blocks: int = 0
    sampled_fraction: float = 0.0
    coverage_upper_bound: float | None = None
    coverage_confidence: float = VERIFY_DEFAULT_CONFIDENCE
    coverage_statement: str | None = None
    sampling_policy: str = VERIFY_POLICY_CAPACITY_AWARE
    target_upper_bound: float | None = None


def resolve_sampling_plan(
    total_size: int,
    block_size: int,
    *,
    fraction: float | None = None,
    sampling_policy: str | None = None,
    target_upper_bound: float | None = None,
    confidence: float = VERIFY_DEFAULT_CONFIDENCE,
) -> SamplingPlan:
    """Resolve how many blocks to sample under the selected capacity/bound policy."""
    if total_size <= 0:
        resolved = sampling_policy or VERIFY_POLICY_CAPACITY_AWARE
        return SamplingPlan(
            policy=resolved,
            total_blocks=0,
            sample_count=0,
            target_upper_bound=target_upper_bound,
            confidence=confidence,
        )

    num_blocks = max(1, (total_size + block_size - 1) // block_size)

    if fraction is not None:
        if fraction >= 1.0:
            return SamplingPlan(
                policy=VERIFY_POLICY_FULL,
                total_blocks=num_blocks,
                sample_count=num_blocks,
                target_upper_bound=0.0,
                confidence=confidence,
            )
        sample_count = max(1, min(num_blocks, int(num_blocks * max(0.0, fraction))))
        return SamplingPlan(
            policy="custom_fraction",
            total_blocks=num_blocks,
            sample_count=sample_count,
            target_upper_bound=target_upper_bound,
            confidence=confidence,
        )

    if sampling_policy == VERIFY_POLICY_FULL or target_upper_bound == 0.0:
        return SamplingPlan(
            policy=VERIFY_POLICY_FULL,
            total_blocks=num_blocks,
            sample_count=num_blocks,
            target_upper_bound=0.0,
            confidence=confidence,
        )

    if sampling_policy == VERIFY_POLICY_LEGACY_CAPPED:
        sample_count = min(
            VERIFY_SAMPLE_MAX_BLOCKS,
            max(VERIFY_SAMPLE_MIN_BLOCKS, int(num_blocks * VERIFY_SAMPLE_FRACTION)),
        )
        return SamplingPlan(
            policy=VERIFY_POLICY_LEGACY_CAPPED,
            total_blocks=num_blocks,
            sample_count=min(sample_count, num_blocks),
            target_upper_bound=None,
            confidence=confidence,
        )

    if sampling_policy == VERIFY_POLICY_PROPORTIONAL:
        sample_count = max(VERIFY_SAMPLE_MIN_BLOCKS, math.ceil(num_blocks * VERIFY_SAMPLE_FRACTION))
        if target_upper_bound is not None:
            sample_count = max(
                sample_count,
                required_samples_for_bound(num_blocks, target_upper_bound, confidence=confidence),
            )
        return SamplingPlan(
            policy=VERIFY_POLICY_PROPORTIONAL,
            total_blocks=num_blocks,
            sample_count=min(sample_count, num_blocks),
            target_upper_bound=target_upper_bound,
            confidence=confidence,
        )

    if sampling_policy == VERIFY_POLICY_TARGET_BOUND or (
        sampling_policy is None and target_upper_bound is not None
    ):
        bound = VERIFY_DEFAULT_TARGET_BOUND if target_upper_bound is None else target_upper_bound
        sample_count = required_samples_for_bound(num_blocks, bound, confidence=confidence)
        return SamplingPlan(
            policy=VERIFY_POLICY_TARGET_BOUND,
            total_blocks=num_blocks,
            sample_count=min(sample_count, num_blocks),
            target_upper_bound=bound,
            confidence=confidence,
        )

    if sampling_policy in (None, VERIFY_POLICY_CAPACITY_AWARE):
        bound = VERIFY_DEFAULT_TARGET_BOUND if target_upper_bound is None else target_upper_bound
        k_bound = required_samples_for_bound(num_blocks, bound, confidence=confidence)
        k_floor = min(num_blocks, max(VERIFY_SAMPLE_MIN_BLOCKS, k_bound))
        if num_blocks <= VERIFY_SAMPLE_KNEE_BLOCKS:
            k_scaled = math.ceil(num_blocks * VERIFY_SAMPLE_FRACTION)
        else:
            k_knee = VERIFY_SAMPLE_KNEE_BLOCKS * VERIFY_SAMPLE_FRACTION
            k_scaled = math.ceil(k_knee * math.sqrt(num_blocks / VERIFY_SAMPLE_KNEE_BLOCKS))
        sample_count = min(num_blocks, max(k_floor, k_scaled))
        return SamplingPlan(
            policy=VERIFY_POLICY_CAPACITY_AWARE,
            total_blocks=num_blocks,
            sample_count=sample_count,
            target_upper_bound=bound,
            confidence=confidence,
        )

    raise ValueError(f"unknown sampling_policy: {sampling_policy!r}")


def _sample_offsets(
    total_size: int,
    block_size: int,
    *,
    rng: random.Random | None = None,
    fraction: float | None = None,
    sampling_policy: str | None = None,
    target_upper_bound: float | None = None,
    confidence: float = VERIFY_DEFAULT_CONFIDENCE,
) -> list[int]:
    plan = resolve_sampling_plan(
        total_size,
        block_size,
        fraction=fraction,
        sampling_policy=sampling_policy,
        target_upper_bound=target_upper_bound,
        confidence=confidence,
    )
    if plan.total_blocks <= 0 or plan.sample_count <= 0:
        return []
    if plan.sample_count >= plan.total_blocks:
        return [i * block_size for i in range(plan.total_blocks)]
    sampler = rng if rng is not None else random
    block_indices = set(sampler.sample(range(plan.total_blocks), plan.sample_count))
    if plan.policy != VERIFY_POLICY_LEGACY_CAPPED:
        # Interrupted wipes and skipped headers survive at the ends, where random draws rarely land.
        block_indices |= {0, plan.total_blocks - 1}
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
    sampling_policy: str | None = None,
    target_upper_bound: float | None = None,
    confidence: float = VERIFY_DEFAULT_CONFIDENCE,
    compute_entropy: bool = False,
    progress_cb: ProgressCallback | None = None,
) -> VerificationResult:
    plan = resolve_sampling_plan(
        total_size,
        block_size,
        fraction=verify_fraction,
        sampling_policy=sampling_policy,
        target_upper_bound=target_upper_bound,
        confidence=confidence,
    )
    offsets = _sample_offsets(
        total_size,
        block_size,
        rng=rng,
        fraction=verify_fraction,
        sampling_policy=sampling_policy,
        target_upper_bound=target_upper_bound,
        confidence=confidence,
    )
    num_blocks = plan.total_blocks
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
    total_to_check = len(offsets)
    bytes_since_report = 0
    for idx, offset in enumerate(offsets, start=1):
        file_obj.seek(offset)
        length = min(block_size, total_size - offset)
        data = file_obj.read(length)

        if len(data) != length:
            entropy = shannon_entropy(data) if (verification_mode == "entropy" or compute_entropy) else None
            failures.append(SampleResult(offset=offset, passed=False, entropy=entropy))
        else:
            entropy: float | None = None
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
                            total_blocks=num_blocks,
                            sampled_fraction=0.0,
                            coverage_upper_bound=None,
                            coverage_confidence=confidence,
                            coverage_statement="Verification unavailable; no coverage bound computed.",
                            sampling_policy=plan.policy,
                            target_upper_bound=plan.target_upper_bound,
                        )
                    passed = data == expected
                else:
                    entropy = shannon_entropy(data)
                    passed = entropy >= DEFAULT_MIN_ENTROPY

            if not passed:
                if entropy is None and compute_entropy:
                    entropy = shannon_entropy(data)
                failures.append(SampleResult(offset=offset, passed=False, entropy=entropy))

        if progress_cb is not None:
            bytes_since_report += length
            if total_to_check <= 64 or bytes_since_report >= CHUNK_SIZE or idx == total_to_check:
                progress_cb(idx, total_to_check)
                bytes_since_report = 0

    samples_checked = len(offsets)
    sampled_fraction = (
        min(1.0, (samples_checked * block_size) / total_size) if total_size > 0 else 0.0
    )
    # The bound needs random draws, so the two fixed end reads earn no credit in it.
    coverage = compute_coverage_bound(
        total_blocks=num_blocks,
        sampled_blocks=plan.sample_count,
        hits=min(len(failures), plan.sample_count),
        confidence=confidence,
    )
    return VerificationResult(
        ok=samples_checked > 0 and not failures,
        fill_mode=fill,
        samples_checked=samples_checked,
        failures=failures,
        offsets_checked=offsets,
        seed_hex=seed_hex,
        keystream_algorithm=used_algo,
        verification_mode=verification_mode,
        total_blocks=num_blocks,
        sampled_fraction=sampled_fraction,
        coverage_upper_bound=coverage.upper_bound_fraction,
        coverage_confidence=coverage.confidence,
        coverage_statement=(
            f"{coverage.statement} The first and last blocks were also read."
            if 0 < plan.sample_count < num_blocks and plan.policy != VERIFY_POLICY_LEGACY_CAPPED
            else coverage.statement
        ),
        sampling_policy=plan.policy,
        target_upper_bound=plan.target_upper_bound,
    )
