"""Measure NIST SP 800-88 Rev. 1 Section 4.7.3 representative sampling baseline.

Splits media of n 4 KiB blocks into S = 1,000 contiguous subsections with
integer boundaries floor(j * n / S). In each subsection of m blocks, sets
L = max(1, ceil(0.05 * m)) and chooses 2 non-overlapping runs of L blocks
uniformly at random among valid placements (or all m blocks if 2L > m), then
adds block 0 and block n - 1. Compares against VERA's capacity_aware results in
study/indep_seeds/results.json and equal-cost uniform sampling with k_rev1.
"""
from __future__ import annotations

import json
import math
import random
import tempfile
import time
from collections import Counter
from pathlib import Path

from app.core.erasure.keystream import keystream_with_algorithm
from app.core.erasure.verifier import verify_pass
from scripts.experiments.compare_verification import (
    CURVE_CASES,
    DEFAULT_SIZES,
    _analytical_detection_prob,
    _fixture_specs,
    _format_size_label,
)

TRIALS = 200
SUBSECTIONS = 1000
PER_LOC_FRACTION = 0.05
_WILSON_Z_95 = 1.959963984540054


def wilson_ci_95(successes: int, trials: int) -> tuple[float, float]:
    """Return 95% Wilson score interval (lower, upper) in [0, 1]."""
    if trials <= 0:
        return 0.0, 0.0
    z = _WILSON_Z_95
    z2 = z * z
    n = float(trials)
    p = successes / n
    denom = 1.0 + z2 / n
    center = (p + z2 / (2.0 * n)) / denom
    margin = (z / denom) * math.sqrt((p * (1.0 - p) / n) + (z2 / (4.0 * n * n)))
    return max(0.0, center - margin), min(1.0, center + margin)


def rev1_sample_blocks(
    total_blocks: int,
    rng: random.Random,
    *,
    subsections: int = SUBSECTIONS,
    per_loc_fraction: float = PER_LOC_FRACTION,
) -> list[int]:
    """Select 4 KiB block indices under NIST SP 800-88 Rev. 1 Section 4.7.3."""
    if total_blocks <= 0:
        return []

    selected: set[int] = set()
    for j in range(subsections):
        start = (j * total_blocks) // subsections
        end = ((j + 1) * total_blocks) // subsections
        m = end - start
        if m <= 0:
            continue
        loc_len = max(1, math.ceil(per_loc_fraction * m))
        if 2 * loc_len > m:
            selected.update(range(start, end))
        else:
            # Valid pairs (s1, s2) with 0 <= s1, s1 + L <= s2, s2 + L <= m
            # biject onto 2-subsets (t1, t2) of range(m - 2*L + 2) via
            # s1 = t1, s2 = t2 + L - 1.
            t1, t2 = sorted(rng.sample(range(m - 2 * loc_len + 2), 2))
            s1 = start + t1
            s2 = start + t2 + loc_len - 1
            selected.update(range(s1, s1 + loc_len))
            selected.update(range(s2, s2 + loc_len))

    selected.add(0)
    selected.add(total_blocks - 1)
    return sorted(selected)


def _coalesce_runs(block_indices: list[int]) -> list[tuple[int, int]]:
    """Group sorted block indices into contiguous [start_block, end_block) runs."""
    if not block_indices:
        return []
    runs: list[tuple[int, int]] = []
    run_start = block_indices[0]
    prev = block_indices[0]
    for blk in block_indices[1:]:
        if blk == prev + 1:
            prev = blk
        else:
            runs.append((run_start, prev + 1))
            run_start = blk
            prev = blk
    runs.append((run_start, prev + 1))
    return runs


def verify_sampled_blocks(
    file_obj,
    total_size: int,
    block_size: int,
    seed: bytes,
    algorithm: str,
    block_indices: list[int],
    *,
    stop_on_first_failure: bool = False,
) -> tuple[bool, int]:
    """Byte-exact check of sampled blocks against VERA's deterministic keystream."""
    dirty_count = 0
    for start_blk, end_blk in _coalesce_runs(block_indices):
        offset = start_blk * block_size
        end_byte = min(total_size, end_blk * block_size)
        length = end_byte - offset
        file_obj.seek(offset)
        data = file_obj.read(length)
        expected, _ = keystream_with_algorithm(seed, offset, length, algorithm=algorithm)
        if len(data) != length or data != expected:
            if stop_on_first_failure:
                return False, 1
            for b in range(start_blk, end_blk):
                rel_start = (b - start_blk) * block_size
                rel_end = min(length, rel_start + block_size)
                if data[rel_start:rel_end] != expected[rel_start:rel_end]:
                    dirty_count += 1
    return dirty_count == 0, dirty_count


def _load_capacity_aware_baseline(repo_root: Path) -> dict[tuple[int, str], dict]:
    indep_path = repo_root / "study" / "indep_seeds" / "results.json"
    rows = json.loads(indep_path.read_text(encoding="utf-8"))
    out: dict[tuple[int, str], dict] = {}
    for row in rows:
        if row["policy"] == "capacity_aware":
            out[(row["size"], row["case"])] = row
    return out


def _format_markdown(payload: dict) -> str:
    lines = [
        "# NIST SP 800-88 Rev. 1 Section 4.7.3 Baseline vs. VERA",
        "",
        f"Trials per (size, case): {payload['trials']}; block size: {payload['block_size']} B; "
        f"wall time: {payload['wall_time_s']:.2f} s.",
        "",
        "## Sample Size (`k_rev1` per size)",
        "",
        "| Size | Total Blocks (`n`) | Subsections (`S`) | `L` (blocks) | `k_rev1` range (mean) | Sampled % | `cap` `k` (%) |",
        "|---|---:|---:|---:|---|---:|---:|",
    ]
    for size_info in payload["k_rev1_by_size"]:
        k_range = (
            f"{size_info['k_min']}"
            if size_info["k_min"] == size_info["k_max"]
            else f"{size_info['k_min']}--{size_info['k_max']} ({size_info['k_mean']:.2f})"
        )
        lines.append(
            f"| {size_info['size_label']} | {size_info['n']:,} | {SUBSECTIONS:,} | {size_info['L']} "
            f"| {k_range} | {size_info['sampled_fraction_pct_mean']:.2f}% "
            f"| {size_info['cap_k']:,} ({size_info['cap_k'] / size_info['n'] * 100:.2f}%) |"
        )

    lines.extend([
        "",
        "## Detection Rates (`hits/200`, 95% Wilson CI) and Equal-Cost Uniform Comparison",
        "",
        "| Size | Fixture | Dirty | Rev. 1 `hits/200` (%) [95% CI] | Equal-cost Uniform (%) | `capacity_aware` `hits/200` (%) [95% CI] |",
        "|---|---|---:|---|---:|---|",
    ])
    for r in payload["rows"]:
        lo, hi = r["wilson_ci_95_pct"]
        clo, chi = r["cap_wilson_ci_95_pct"]
        lines.append(
            f"| {r['size_label']} | `{r['case']}` | {r['dirty_actual']:,} "
            f"| {r['hits']}/{r['trials']} ({r['detection_pct']:.1f}%) [{lo:.1f}, {hi:.1f}] "
            f"| {r['equal_cost_uniform_pct_mean']:.1f}% "
            f"| {r['cap_hits']}/{r['cap_trials']} ({r['cap_detection_pct']:.1f}%) [{clo:.1f}, {chi:.1f}] |"
        )
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    t_start = time.perf_counter()
    repo_root = Path(__file__).resolve().parents[2]
    out_dir = repo_root / "study" / "rev1_baseline"
    out_dir.mkdir(parents=True, exist_ok=True)
    cap_baseline = _load_capacity_aware_baseline(repo_root)

    rows: list[dict] = []
    size_summaries: list[dict] = []

    for size in DEFAULT_SIZES:
        size_label = _format_size_label(size)
        size_k_counts: Counter[int] = Counter()
        size_n = 0
        size_cap_k = 0
        with tempfile.TemporaryDirectory(dir=str(out_dir)) as td:
            for case, builder in _fixture_specs(Path(td), size):
                if case not in CURVE_CASES:
                    continue
                fix = builder()
                n = size // fix.block_size
                size_n = n
                cap_row = cap_baseline[(size, case)]
                size_cap_k = cap_row["k"]

                with open(fix.image_path, "rb") as f:
                    full = verify_pass(
                        f,
                        size,
                        "random",
                        block_size=fix.block_size,
                        seed=fix.wipe_seed,
                        expected_algorithm=fix.keystream_algorithm,
                        verify_fraction=1.0,
                    )
                    actual_dirty = len(full.failures)

                    # Sanity check: force sampler to read all blocks (per_loc_fraction=1.0)
                    # and confirm it flags the exact same dirty count as verify_pass(..., 1.0).
                    all_blocks = rev1_sample_blocks(
                        n, random.Random(f"sanity/{case}/{size}"), per_loc_fraction=1.0
                    )
                    assert len(all_blocks) == n, f"Expected {n} blocks, got {len(all_blocks)}"
                    all_ok, sanity_dirty = verify_sampled_blocks(
                        f,
                        size,
                        fix.block_size,
                        fix.wipe_seed,
                        fix.keystream_algorithm,
                        all_blocks,
                        stop_on_first_failure=False,
                    )
                    assert sanity_dirty == actual_dirty, (
                        f"Sanity mismatch on {case} ({size_label}): "
                        f"sampler dirty={sanity_dirty} vs verify_pass={actual_dirty}"
                    )
                    assert all_ok == full.ok

                    hits = 0
                    trial_ks: list[int] = []
                    trial_uniform_probs: list[float] = []
                    for i in range(TRIALS):
                        rng = random.Random(f"rev1/{case}/{size}/{i}")
                        blocks = rev1_sample_blocks(n, rng)
                        k_trial = len(blocks)
                        trial_ks.append(k_trial)
                        size_k_counts[k_trial] += 1
                        trial_uniform_probs.append(
                            _analytical_detection_prob(n, actual_dirty, k_trial)
                        )
                        ok, _ = verify_sampled_blocks(
                            f,
                            size,
                            fix.block_size,
                            fix.wipe_seed,
                            fix.keystream_algorithm,
                            blocks,
                            stop_on_first_failure=True,
                        )
                        if not ok:
                            hits += 1

                lo, hi = wilson_ci_95(hits, TRIALS)
                cap_lo, cap_hi = wilson_ci_95(cap_row["hits"], cap_row["trials"])
                k_min = min(trial_ks)
                k_max = max(trial_ks)
                k_mean = sum(trial_ks) / len(trial_ks)
                eq_mean = sum(trial_uniform_probs) / len(trial_uniform_probs)
                row = {
                    "size": size,
                    "size_label": size_label,
                    "case": case,
                    "n": n,
                    "dirty_nominal": fix.dirty_blocks,
                    "dirty_actual": actual_dirty,
                    "sanity_check_ok": True,
                    "k_rev1_min": k_min,
                    "k_rev1_max": k_max,
                    "k_rev1_mean": round(k_mean, 4),
                    "sampled_fraction_pct_mean": round((k_mean / n) * 100.0, 4),
                    "hits": hits,
                    "trials": TRIALS,
                    "detection_pct": round((hits / TRIALS) * 100.0, 2),
                    "wilson_ci_95_pct": [round(lo * 100.0, 2), round(hi * 100.0, 2)],
                    "equal_cost_uniform_prob_mean": eq_mean,
                    "equal_cost_uniform_pct_mean": round(eq_mean * 100.0, 2),
                    "equal_cost_uniform_pct_at_k_min": round(
                        _analytical_detection_prob(n, actual_dirty, k_min) * 100.0, 2
                    ),
                    "equal_cost_uniform_pct_at_k_max": round(
                        _analytical_detection_prob(n, actual_dirty, k_max) * 100.0, 2
                    ),
                    "cap_k": cap_row["k"],
                    "cap_hits": cap_row["hits"],
                    "cap_trials": cap_row["trials"],
                    "cap_detection_pct": round((cap_row["hits"] / cap_row["trials"]) * 100.0, 2),
                    "cap_wilson_ci_95_pct": [round(cap_lo * 100.0, 2), round(cap_hi * 100.0, 2)],
                    "cap_analytical_pct": round(cap_row["anal_actual"] * 100.0, 2),
                }
                print(json.dumps(row), flush=True)
                rows.append(row)
                Path(fix.image_path).unlink(missing_ok=True)

        total_trials_size = sum(size_k_counts.values())
        k_mean_size = sum(k * c for k, c in size_k_counts.items()) / total_trials_size
        m_min = min(((j + 1) * size_n) // SUBSECTIONS - (j * size_n) // SUBSECTIONS for j in range(SUBSECTIONS))
        m_max = max(((j + 1) * size_n) // SUBSECTIONS - (j * size_n) // SUBSECTIONS for j in range(SUBSECTIONS))
        l_min = max(1, math.ceil(PER_LOC_FRACTION * m_min))
        l_max = max(1, math.ceil(PER_LOC_FRACTION * m_max))
        size_summaries.append({
            "size": size,
            "size_label": size_label,
            "n": size_n,
            "m_min": m_min,
            "m_max": m_max,
            "L": l_min if l_min == l_max else f"{l_min}--{l_max}",
            "k_min": min(size_k_counts),
            "k_max": max(size_k_counts),
            "k_mean": round(k_mean_size, 4),
            "k_histogram": {str(k): size_k_counts[k] for k in sorted(size_k_counts)},
            "sampled_fraction_pct_mean": round((k_mean_size / size_n) * 100.0, 4),
            "cap_k": size_cap_k,
        })

    wall_time_s = time.perf_counter() - t_start
    payload = {
        "trials": TRIALS,
        "subsections": SUBSECTIONS,
        "per_loc_fraction": PER_LOC_FRACTION,
        "block_size": 4096,
        "wall_time_s": round(wall_time_s, 2),
        "k_rev1_by_size": size_summaries,
        "rows": rows,
    }
    (out_dir / "results.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    (out_dir / "results.md").write_text(_format_markdown(payload), encoding="utf-8")
    print(f"Done in {wall_time_s:.2f} s. Wrote {out_dir / 'results.json'} and {out_dir / 'results.md'}")


if __name__ == "__main__":
    main()
