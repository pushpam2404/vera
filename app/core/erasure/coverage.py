"""Statistical coverage bounds for post-wipe block-sampling verification.

When a verifier samples `k` distinct blocks without replacement out of `n`
addressable blocks and observes `hits` failures (typically `0`), sampling alone
cannot prove all `n` blocks were wiped. This module computes an upper confidence
bound on the fraction (and count) of blocks that could still retain data.

Model:
  Exact hypergeometric upper confidence bound (sampling without replacement from
  a finite population of `n` blocks) computed with pure stdlib arithmetic
  (`math.lgamma` and binary search):

      M_upper = max { M in [hits, n - (k - hits)] : P(X <= hits | n, M, k) > 1 - c }

  where `X ~ Hypergeometric(N=n, K=M, n=k)` and `c` is the confidence level
  (default 0.95).

  For large `n >> k` and `hits == 0`, this converges to the binomial upper bound
  `1 - (1 - c) ** (1 / k)` and the "rule of three" approximation `3 / k` at 95%
  confidence (Jovanovic & Levy, 1997, *The American Statistician*, 51(2), 137-139).
  When `k >= n` (every addressable block was verified) and `hits == 0`, the upper
  bound is `0.0`.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

_HOST_INTERFACE_CAVEAT = "Blocks not addressable through the host interface were not examined."


@dataclass(frozen=True)
class CoverageBound:
    total_blocks: int
    sampled_blocks: int
    hits: int
    confidence: float
    upper_bound_fraction: float
    upper_bound_blocks: int
    full_verification: bool
    method: str
    statement: str


def _log_comb(n: int, k: int) -> float:
    if k < 0 or k > n:
        return -math.inf
    return math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1)


def _hypergeom_cdf(hits: int, total_blocks: int, dirty_blocks: int, sampled_blocks: int) -> float:
    """Return P(X <= hits) for X ~ Hypergeometric(total_blocks, dirty_blocks, sampled_blocks)."""
    log_denom = _log_comb(total_blocks, sampled_blocks)
    lo = max(0, sampled_blocks - (total_blocks - dirty_blocks))
    hi = min(hits, dirty_blocks, sampled_blocks)
    if hi < lo:
        return 0.0
    total_prob = 0.0
    for x in range(lo, hi + 1):
        log_p = _log_comb(dirty_blocks, x) + _log_comb(total_blocks - dirty_blocks, sampled_blocks - x) - log_denom
        total_prob += math.exp(log_p)
    return min(1.0, total_prob)


def hypergeometric_upper_bound(
    total_blocks: int,
    sampled_blocks: int,
    hits: int = 0,
    confidence: float = 0.95,
) -> tuple[float, int]:
    """Return `(upper_bound_fraction, upper_bound_blocks)` at `confidence`.

    Uses exact finite-population hypergeometric probabilities (pure stdlib).
    """
    if not (0.0 < confidence < 1.0):
        raise ValueError(f"confidence must be in (0, 1), got {confidence!r}")
    if hits < 0:
        raise ValueError(f"hits must be >= 0, got {hits!r}")
    if total_blocks <= 0:
        return 0.0, 0
    if sampled_blocks <= 0:
        return 1.0, total_blocks
    if hits > sampled_blocks:
        raise ValueError(f"hits ({hits}) cannot exceed sampled_blocks ({sampled_blocks})")

    k = min(sampled_blocks, total_blocks)
    if k == total_blocks:
        return hits / total_blocks, hits

    alpha = 1.0 - confidence
    max_possible_dirty = total_blocks - (k - hits)
    lo = hits
    hi = max_possible_dirty

    # Monotonicity: as dirty_blocks M increases, P(X <= hits | M) decreases.
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if _hypergeom_cdf(hits, total_blocks, mid, k) > alpha:
            lo = mid
        else:
            hi = mid - 1

    # Partial sampling leaves (total_blocks - k) >= 1 unexamined blocks, so it can
    # never yield a 0.0 upper bound; only full verification (k == total_blocks) does.
    upper_blocks = max(1, lo)
    return upper_blocks / total_blocks, upper_blocks


def _format_pct(fraction: float) -> str:
    pct = fraction * 100.0
    if pct == 0.0:
        return "0%"
    # Round up: these are upper limits, so rounding to nearest could understate them.
    digits = 1 if pct >= 0.1 else 2
    scale = 10**digits
    return f"{math.ceil(round(pct * scale, 9)) / scale:.{digits}f}%"


def format_coverage_statement(
    total_blocks: int,
    sampled_blocks: int,
    hits: int,
    confidence: float,
    upper_bound_fraction: float,
) -> str:
    """Format a non-overclaiming human-readable coverage summary."""
    if total_blocks <= 0 or sampled_blocks <= 0:
        return f"No blocks were sampled ({sampled_blocks} of {total_blocks}). {_HOST_INTERFACE_CAVEAT}"

    full_verification = sampled_blocks >= total_blocks
    conf_pct = round(confidence * 100)
    pct_str = _format_pct(upper_bound_fraction)

    if hits == 0 and full_verification:
        return (
            f"0 of {sampled_blocks} blocks (100% of {total_blocks} addressable blocks) "
            f"retained data; upper bound is 0% (full addressable-range verification). "
            f"{_HOST_INTERFACE_CAVEAT}"
        )
    if hits == 0:
        return (
            f"0 of {sampled_blocks} sampled blocks (of {total_blocks} addressable blocks) "
            f"retained data; at {conf_pct}% confidence at most {pct_str} of blocks could "
            f"retain data. {_HOST_INTERFACE_CAVEAT}"
        )
    return (
        f"{hits} of {sampled_blocks} sampled blocks (of {total_blocks} addressable blocks) "
        f"failed verification (retained non-matching data); at {conf_pct}% confidence at most "
        f"{pct_str} of blocks could retain data. {_HOST_INTERFACE_CAVEAT}"
    )


def compute_coverage_bound(
    total_blocks: int,
    sampled_blocks: int,
    hits: int = 0,
    confidence: float = 0.95,
) -> CoverageBound:
    """Compute the exact hypergeometric upper bound and its honest summary text."""
    fraction, blocks = hypergeometric_upper_bound(
        total_blocks=total_blocks,
        sampled_blocks=sampled_blocks,
        hits=hits,
        confidence=confidence,
    )
    full = total_blocks > 0 and sampled_blocks >= total_blocks
    statement = format_coverage_statement(
        total_blocks=total_blocks,
        sampled_blocks=sampled_blocks,
        hits=hits,
        confidence=confidence,
        upper_bound_fraction=fraction,
    )
    return CoverageBound(
        total_blocks=total_blocks,
        sampled_blocks=sampled_blocks,
        hits=hits,
        confidence=confidence,
        upper_bound_fraction=fraction,
        upper_bound_blocks=blocks,
        full_verification=full,
        method="hypergeometric_exact",
        statement=statement,
    )


def required_samples_for_bound(
    total_blocks: int,
    target_upper_bound: float,
    *,
    confidence: float = 0.95,
    hits: int = 0,
) -> int:
    """Return the minimum sample count `k` in `[0, total_blocks]` achieving
    `upper_bound_fraction <= target_upper_bound` at `confidence`.

    A `target_upper_bound` of `0.0` returns `total_blocks` because full
    verification is the only way to achieve a 0% statistical upper bound.
    """
    if not (0.0 < confidence < 1.0):
        raise ValueError(f"confidence must be in (0, 1), got {confidence!r}")
    if not (0.0 <= target_upper_bound <= 1.0):
        raise ValueError(f"target_upper_bound must be in [0, 1], got {target_upper_bound!r}")
    if hits < 0:
        raise ValueError(f"hits must be >= 0, got {hits!r}")
    if total_blocks <= 0:
        return 0
    if target_upper_bound == 0.0:
        return total_blocks

    # For hits == 0, the infinite-population binomial sample size is an upper
    # bound on the finite-population hypergeometric requirement, keeping binary
    # search O(log k) even at multi-terabyte block counts.
    hi = total_blocks
    if hits == 0 and target_upper_bound < 1.0:
        binom_k = math.ceil(math.log(1.0 - confidence) / math.log(1.0 - target_upper_bound))
        candidate_hi = min(total_blocks, max(1, binom_k))
        if hypergeometric_upper_bound(total_blocks, candidate_hi, hits=0, confidence=confidence)[0] <= target_upper_bound:
            hi = candidate_hi

    lo = max(1, hits)
    if lo >= total_blocks:
        return total_blocks
    while lo < hi:
        mid = (lo + hi) // 2
        frac, _ = hypergeometric_upper_bound(total_blocks, mid, hits=hits, confidence=confidence)
        if frac <= target_upper_bound:
            hi = mid
        else:
            lo = mid + 1
    return lo
