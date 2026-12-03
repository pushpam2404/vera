"""Side-by-side comparison of three post-erase verification methods (Deliverable A).

Runs across 16 MiB, 512 MiB, and 2 GiB raw disk images (no physical hardware):
  1. Sampled read-back / entropy (looks_random >= 7.5 bits/byte, block_size=4096)
  2. Exact keystream comparison (verify_pass(..., seed=...), sampled & full 100%)
  3. Recovery-engine scan (run_recovery_scan() across pytsk3, PhotoRec, bulk_extractor)

Usage:
    .venv/bin/python -m scripts.experiments.compare_verification --out-dir ./study/compare
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import platform
import random
import statistics
import sys
import tempfile
import time
from pathlib import Path

from app.config.constants import (
    CHUNK_SIZE,
    VERIFY_POLICY_CAPACITY_AWARE,
    VERIFY_POLICY_LEGACY_CAPPED,
    VERIFY_POLICY_PROPORTIONAL,
)
from app.core.audit.ledger import AuditLedger
from app.core.erasure.coverage import compute_coverage_bound
from app.core.erasure.verifier import resolve_sampling_plan, verify_pass
from app.core.recovery.scan_service import run_recovery_scan
from app.utils.entropy import chi_square_uniformity, looks_random, shannon_entropy
from tests.fixtures.fat_image import make_fat16_image_with_deleted_file
from tests.fixtures.negative_controls import (
    DEFAULT_BLOCK_SIZE,
    DEFAULT_IMAGE_SIZE,
    DEFAULT_WIPE_SEED,
    NegativeControlFixture,
    make_clean_wiped_image,
    make_encrypted_residue_image,
    make_metadata_only_survivor_image,
    make_partial_wipe_image,
    make_positive_control_image,
    make_tail_only_survivor_image,
)

_HERMETIC_KEY = b"compare-verification-hermetic-key"
DEFAULT_SIZES = (
    16 * 1024 * 1024,
    512 * 1024 * 1024,
    2 * 1024 * 1024 * 1024,
)
CURVE_CASES = (
    "partial_wipe_50pct",
    "partial_wipe_10pct",
    "partial_wipe_1pct",
    "partial_wipe_0_1pct",
    "partial_wipe_0_05pct",
    "tail_only_survivor",
    "metadata_only_survivor",
)


def _format_size_label(size_bytes: int) -> str:
    if size_bytes >= 1024**3 and size_bytes % (1024**3) == 0:
        return f"{size_bytes // (1024**3)} GiB"
    if size_bytes >= 1024**2 and size_bytes % (1024**2) == 0:
        return f"{size_bytes // (1024**2)} MiB"
    return f"{size_bytes} B"


def parse_size_arg(raw: str) -> int:
    text = raw.strip().upper()
    if text.endswith("GIB") or text.endswith("G"):
        num = text.removesuffix("GIB").removesuffix("G")
        return int(num) * 1024**3
    if text.endswith("MIB") or text.endswith("M"):
        num = text.removesuffix("MIB").removesuffix("M")
        return int(num) * 1024**2
    return int(text)


def _throughput_mb_s(num_bytes: int, elapsed_ms: float) -> float:
    if elapsed_ms <= 0.0:
        return 0.0
    return round((num_bytes / 1_000_000.0) / (elapsed_ms / 1000.0), 2)


def _throughput_mib_s(num_bytes: int, elapsed_ms: float) -> float:
    if elapsed_ms <= 0.0:
        return 0.0
    return round((num_bytes / (1024.0 * 1024.0)) / (elapsed_ms / 1000.0), 2)


def _sha256_file(path: str) -> str | None:
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except OSError:
        return None


def _verdict_from_bool(ok: bool) -> str:
    return "CLEAN" if ok else "DIRTY"


def _quantify_block_distributions(image_path: str, block_size: int) -> dict:
    """Stream-measure Shannon entropy and chi-square across every block in an image."""
    entropies: list[float] = []
    chi_squares: list[float] = []
    entropy_passes = 0
    with open(image_path, "rb") as f:
        while True:
            block = f.read(block_size)
            if not block:
                break
            entropies.append(shannon_entropy(block))
            chi_squares.append(chi_square_uniformity(block))
            if looks_random(block):
                entropy_passes += 1
    return {
        "total_blocks": len(entropies),
        "entropy_min": round(min(entropies), 4),
        "entropy_mean": round(statistics.mean(entropies), 4),
        "entropy_max": round(max(entropies), 4),
        "entropy_stdev": round(statistics.stdev(entropies), 4) if len(entropies) > 1 else 0.0,
        "blocks_passing_looks_random": entropy_passes,
        "fraction_passing_looks_random": round(entropy_passes / len(entropies), 6),
        "chi_square_min": round(min(chi_squares), 2),
        "chi_square_mean": round(statistics.mean(chi_squares), 2),
        "chi_square_max": round(max(chi_squares), 2),
    }


def _analytical_detection_prob(total_blocks: int, dirty_blocks: int, sample_count: int) -> float:
    """Exact 1 - P(0 hits) for hypergeometric sampling without replacement."""
    if dirty_blocks <= 0 or sample_count <= 0:
        return 0.0
    if sample_count > total_blocks - dirty_blocks:
        return 1.0
    p_zero = math.comb(total_blocks - dirty_blocks, sample_count) / math.comb(total_blocks, sample_count)
    return 1.0 - p_zero


def _run_sampling_trials(
    fix: NegativeControlFixture,
    trials: int,
    *,
    sampling_policy: str = VERIFY_POLICY_CAPACITY_AWARE,
) -> dict:
    """Measure empirical detection rates for sampled entropy vs sampled exact keystream."""
    m1_hits = 0
    m2_hits = 0
    sample_count = 0
    sampled_fraction = 0.0
    coverage_upper_bound = None
    with open(fix.image_path, "rb") as f:
        for seed_idx in range(trials):
            r1 = verify_pass(
                f,
                fix.size_bytes,
                "random",
                block_size=fix.block_size,
                seed=None,
                rng=random.Random(seed_idx),
                sampling_policy=sampling_policy,
            )
            r2 = verify_pass(
                f,
                fix.size_bytes,
                "random",
                block_size=fix.block_size,
                seed=fix.wipe_seed,
                expected_algorithm=fix.keystream_algorithm,
                rng=random.Random(seed_idx),
                sampling_policy=sampling_policy,
            )
            sample_count = r2.samples_checked
            sampled_fraction = r2.sampled_fraction
            coverage_upper_bound = r2.coverage_upper_bound
            if not r1.ok:
                m1_hits += 1
            if not r2.ok:
                m2_hits += 1

    total_blocks = fix.size_bytes // fix.block_size
    return {
        "sampling_policy": sampling_policy,
        "trials": trials,
        "sample_count": sample_count,
        "sampled_fraction": sampled_fraction,
        "coverage_upper_bound": coverage_upper_bound,
        "dirty_blocks": fix.dirty_blocks,
        "total_blocks": total_blocks,
        "surviving_fraction": fix.surviving_fraction,
        "m1_entropy_detected": m1_hits,
        "m1_entropy_detection_rate": round(m1_hits / trials, 4),
        "m2_exact_sampled_detected": m2_hits,
        "m2_exact_sampled_detection_rate": round(m2_hits / trials, 4),
        # Unrounded: rounding here and again at display time turned 16.945% into 17.0%.
        "analytical_detection_prob": _analytical_detection_prob(
            total_blocks, fix.dirty_blocks, sample_count
        ),
    }


def _evaluate_fixture(
    fix: NegativeControlFixture,
    work_dir: Path,
    rng_seed: int = 0,
    *,
    sampling_policy: str = VERIFY_POLICY_CAPACITY_AWARE,
) -> dict:
    """Run Method 1, Method 2 (sampled & full), and Method 3 on the same image."""
    with open(fix.image_path, "rb") as f:
        t0 = time.perf_counter()
        m1 = verify_pass(
            f,
            fix.size_bytes,
            "random",
            block_size=fix.block_size,
            seed=None,
            rng=random.Random(rng_seed),
            sampling_policy=sampling_policy,
        )
        m1_ms = (time.perf_counter() - t0) * 1000.0

        t0 = time.perf_counter()
        m2_sampled = verify_pass(
            f,
            fix.size_bytes,
            "random",
            block_size=fix.block_size,
            seed=fix.wipe_seed,
            expected_algorithm=fix.keystream_algorithm,
            rng=random.Random(rng_seed),
            sampling_policy=sampling_policy,
        )
        m2_sampled_ms = (time.perf_counter() - t0) * 1000.0

        t0 = time.perf_counter()
        m2_full = verify_pass(
            f,
            fix.size_bytes,
            "random",
            block_size=fix.block_size,
            seed=fix.wipe_seed,
            expected_algorithm=fix.keystream_algorithm,
            verify_fraction=1.0,
        )
        m2_full_ms = (time.perf_counter() - t0) * 1000.0

    size_tag = _format_size_label(fix.size_bytes).replace(" ", "_")
    scan_dir = work_dir / f"scan_{size_tag}_{fix.name}"
    ledger = AuditLedger(work_dir / f"audit_{size_tag}_{fix.name}.sqlite3", hmac_key=_HERMETIC_KEY)
    try:
        t0 = time.perf_counter()
        scan = run_recovery_scan(fix.image_path, str(scan_dir), ledger)
        m3_ms = (time.perf_counter() - t0) * 1000.0
    finally:
        ledger.close()

    # Same rule as the app (ScanSummary.erase_verdict): only file-recovery engines
    # decide; bulk_extractor is excluded because its regexes match random bytes.
    m3_verdict = scan.erase_verdict.upper().replace("DATA_FOUND", "DIRTY")
    # The old rule (any engine's hit = DIRTY) is kept so the bulk_extractor
    # false-positive finding in preliminary_results.md stays reproducible.
    if not scan.check_performed:
        m3_verdict_incl_be = "NOT_PERFORMED"
    else:
        m3_verdict_incl_be = "DIRTY" if scan.candidates else "CLEAN"

    per_engine = {
        r.name: {"status": r.status, "candidates_found": r.candidates_found, "error": r.error}
        for r in scan.engine_runs
    }
    planted_matched = bool(
        fix.planted_sha256
        and any(_sha256_file(c.recovered_path) == fix.planted_sha256 for c in scan.candidates)
    )

    m1_verdict = _verdict_from_bool(m1.ok)
    m2s_verdict = _verdict_from_bool(m2_sampled.ok)
    m2f_verdict = _verdict_from_bool(m2_full.ok)

    m1_bytes = m1.samples_checked * fix.block_size
    m2s_bytes = m2_sampled.samples_checked * fix.block_size
    m2f_bytes = fix.size_bytes

    return {
        "case": fix.name,
        "description": fix.description,
        "size_bytes": fix.size_bytes,
        "block_size": fix.block_size,
        "dirty_blocks": fix.dirty_blocks,
        "surviving_fraction": fix.surviving_fraction,
        "planted_type": fix.planted_type,
        "method1_sampled_entropy": {
            "verdict": m1_verdict,
            "time_ms": round(m1_ms, 2),
            "bytes_read": m1_bytes,
            "throughput_mb_s": _throughput_mb_s(m1_bytes, m1_ms),
            "throughput_mib_s": _throughput_mib_s(m1_bytes, m1_ms),
            "samples_checked": m1.samples_checked,
            "sampled_fraction": m1.sampled_fraction,
            "failures": len(m1.failures),
            "coverage_upper_bound": m1.coverage_upper_bound,
        },
        "method2_exact_sampled": {
            "verdict": m2s_verdict,
            "time_ms": round(m2_sampled_ms, 2),
            "bytes_read": m2s_bytes,
            "throughput_mb_s": _throughput_mb_s(m2s_bytes, m2_sampled_ms),
            "throughput_mib_s": _throughput_mib_s(m2s_bytes, m2_sampled_ms),
            "samples_checked": m2_sampled.samples_checked,
            "sampled_fraction": m2_sampled.sampled_fraction,
            "failures": len(m2_sampled.failures),
            "coverage_upper_bound": m2_sampled.coverage_upper_bound,
        },
        "method2_exact_full": {
            "verdict": m2f_verdict,
            "time_ms": round(m2_full_ms, 2),
            "bytes_read": m2f_bytes,
            "throughput_mb_s": _throughput_mb_s(m2f_bytes, m2_full_ms),
            "throughput_mib_s": _throughput_mib_s(m2f_bytes, m2_full_ms),
            "samples_checked": m2_full.samples_checked,
            "sampled_fraction": m2_full.sampled_fraction,
            "failures": len(m2_full.failures),
            "coverage_upper_bound": m2_full.coverage_upper_bound,
        },
        "method3_recovery_scan": {
            "verdict": m3_verdict,
            "verdict_rule": "file-recovery engines only (bulk_extractor excluded)",
            "verdict_including_bulk_extractor": m3_verdict_incl_be,
            "time_ms": round(m3_ms, 2),
            "bytes_scanned": fix.size_bytes,
            "throughput_mb_s": _throughput_mb_s(fix.size_bytes, m3_ms),
            "throughput_mib_s": _throughput_mib_s(fix.size_bytes, m3_ms),
            "total_candidates": len(scan.candidates),
            "per_engine": per_engine,
            "planted_sha256_recovered": planted_matched,
        },
        "disagreements": {
            "m1_clean_m2_sampled_dirty": m1_verdict == "CLEAN" and m2s_verdict == "DIRTY",
            "m1_clean_m2_full_dirty": m1_verdict == "CLEAN" and m2f_verdict == "DIRTY",
            "m1_clean_m3_dirty": m1_verdict == "CLEAN" and m3_verdict == "DIRTY",
            "m2_sampled_clean_m3_dirty": m2s_verdict == "CLEAN" and m3_verdict == "DIRTY",
        },
    }


def _make_plaintext_positive_control(image_path: str, size_bytes: int = DEFAULT_IMAGE_SIZE) -> NegativeControlFixture:
    """Plain-text FAT16 positive control (pytsk3 recovers, PhotoRec does not)."""
    res = make_fat16_image_with_deleted_file(image_path, size_bytes=size_bytes)
    return NegativeControlFixture(
        name="positive_control_fat16_plaintext",
        description="Unwiped FAT16 volume with deleted plain-text file (pytsk3 only).",
        image_path=res.image_path,
        size_bytes=size_bytes,
        block_size=DEFAULT_BLOCK_SIZE,
        wipe_seed=DEFAULT_WIPE_SEED,
        keystream_algorithm="aes-ctr",
        surviving_fraction=1.0,
        dirty_blocks=size_bytes // DEFAULT_BLOCK_SIZE,
        planted_sha256=res.deleted_file_sha256,
        planted_type="fat16_deleted_txt",
    )


def _measure_default_chunk_sampling(fix: NegativeControlFixture) -> dict:
    """Measure verify_pass() under its default block_size=CHUNK_SIZE (4 MiB)."""
    with open(fix.image_path, "rb") as f:
        t0 = time.perf_counter()
        res = verify_pass(
            f,
            fix.size_bytes,
            "random",
            seed=fix.wipe_seed,
            expected_algorithm=fix.keystream_algorithm,
            rng=random.Random(0),
        )
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
    bytes_read = min(fix.size_bytes, res.samples_checked * CHUNK_SIZE)
    return {
        "block_size_bytes": CHUNK_SIZE,
        "total_blocks": res.total_blocks,
        "samples_checked": res.samples_checked,
        "sampled_fraction": res.sampled_fraction,
        "time_ms": round(elapsed_ms, 2),
        "throughput_mb_s": _throughput_mb_s(bytes_read, elapsed_ms),
        "coverage_upper_bound": res.coverage_upper_bound,
    }


def _fixture_specs(img_dir: Path, size_bytes: int):
    tag = _format_size_label(size_bytes).replace(" ", "_")
    return [
        ("positive_control_fat16_plaintext", lambda: _make_plaintext_positive_control(str(img_dir / f"{tag}_pos_plaintext.img"), size_bytes=size_bytes)),
        ("positive_control_unwiped", lambda: make_positive_control_image(str(img_dir / f"{tag}_pos_pdf.img"), size_bytes=size_bytes)),
        ("clean_control_wiped", lambda: make_clean_wiped_image(str(img_dir / f"{tag}_clean.img"), size_bytes=size_bytes)),
        ("encrypted_residue", lambda: make_encrypted_residue_image(str(img_dir / f"{tag}_encrypted_residue.img"), size_bytes=size_bytes)),
        ("partial_wipe_50pct", lambda: make_partial_wipe_image(str(img_dir / f"{tag}_partial_50.img"), 0.50, size_bytes=size_bytes, name="partial_wipe_50pct")),
        ("partial_wipe_10pct", lambda: make_partial_wipe_image(str(img_dir / f"{tag}_partial_10.img"), 0.10, size_bytes=size_bytes, name="partial_wipe_10pct")),
        ("partial_wipe_1pct", lambda: make_partial_wipe_image(str(img_dir / f"{tag}_partial_1.img"), 0.01, size_bytes=size_bytes, name="partial_wipe_1pct")),
        ("partial_wipe_0_1pct", lambda: make_partial_wipe_image(str(img_dir / f"{tag}_partial_0_1.img"), 0.001, size_bytes=size_bytes, name="partial_wipe_0_1pct")),
        ("partial_wipe_0_05pct", lambda: make_partial_wipe_image(str(img_dir / f"{tag}_partial_0_05.img"), 0.0005, size_bytes=size_bytes, name="partial_wipe_0_05pct")),
        ("tail_only_survivor", lambda: make_tail_only_survivor_image(str(img_dir / f"{tag}_tail_only.img"), tail_blocks=2, size_bytes=size_bytes)),
        ("metadata_only_survivor", lambda: make_metadata_only_survivor_image(str(img_dir / f"{tag}_metadata_only.img"), size_bytes=size_bytes)),
    ]


def _summarize_throughput(results: list[dict]) -> dict:
    summary: dict[str, dict] = {}
    for key, label in (
        ("method1_sampled_entropy", "M1 Sampled Entropy (4 KiB)"),
        ("method2_exact_sampled", "M2 Exact Sampled (4 KiB)"),
        ("method2_exact_full", "M2 Exact Full (100%)"),
        ("method3_recovery_scan", "M3 Recovery Scan"),
    ):
        times = [r[key]["time_ms"] for r in results]
        tputs_mb = [r[key]["throughput_mb_s"] for r in results]
        tputs_mib = [r[key]["throughput_mib_s"] for r in results]
        entry = {
            "label": label,
            "time_ms_mean": round(statistics.mean(times), 2),
            "time_ms_min": round(min(times), 2),
            "time_ms_max": round(max(times), 2),
            "throughput_mb_s_mean": round(statistics.mean(tputs_mb), 2),
            "throughput_mib_s_mean": round(statistics.mean(tputs_mib), 2),
        }
        if "sampled_fraction" in results[0][key]:
            entry["samples_checked"] = results[0][key]["samples_checked"]
            entry["sampled_fraction"] = results[0][key]["sampled_fraction"]
        summary[key] = entry
    return summary


def _measure_policy_comparison(fix: NegativeControlFixture) -> dict[str, dict]:
    """Measure clean-image wall-clock, sampled fraction, and bound across policies."""
    out: dict[str, dict] = {}
    with open(fix.image_path, "rb") as f:
        for policy in (
            VERIFY_POLICY_LEGACY_CAPPED,
            VERIFY_POLICY_CAPACITY_AWARE,
            VERIFY_POLICY_PROPORTIONAL,
        ):
            t0 = time.perf_counter()
            res = verify_pass(
                f,
                fix.size_bytes,
                "random",
                block_size=fix.block_size,
                seed=fix.wipe_seed,
                expected_algorithm=fix.keystream_algorithm,
                rng=random.Random(0),
                sampling_policy=policy,
            )
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            bytes_read = res.samples_checked * fix.block_size
            out[policy] = {
                "sampling_policy": res.sampling_policy,
                "samples_checked": res.samples_checked,
                "total_blocks": res.total_blocks,
                "sampled_fraction": res.sampled_fraction,
                "coverage_upper_bound": res.coverage_upper_bound,
                "time_ms": round(elapsed_ms, 2),
                "throughput_mb_s": _throughput_mb_s(bytes_read, elapsed_ms),
            }

        # Also measure full-read throughput with compute_entropy=True vs False (Finding 2)
        t0 = time.perf_counter()
        full_no_ent = verify_pass(
            f,
            fix.size_bytes,
            "random",
            block_size=fix.block_size,
            seed=fix.wipe_seed,
            expected_algorithm=fix.keystream_algorithm,
            verify_fraction=1.0,
            compute_entropy=False,
        )
        full_no_ent_ms = (time.perf_counter() - t0) * 1000.0

        t0 = time.perf_counter()
        full_with_ent = verify_pass(
            f,
            fix.size_bytes,
            "random",
            block_size=fix.block_size,
            seed=fix.wipe_seed,
            expected_algorithm=fix.keystream_algorithm,
            verify_fraction=1.0,
            compute_entropy=True,
        )
        full_with_ent_ms = (time.perf_counter() - t0) * 1000.0
        out["full_no_entropy"] = {
            "samples_checked": full_no_ent.samples_checked,
            "time_ms": round(full_no_ent_ms, 2),
            "throughput_mb_s": _throughput_mb_s(fix.size_bytes, full_no_ent_ms),
        }
        out["full_with_entropy"] = {
            "samples_checked": full_with_ent.samples_checked,
            "time_ms": round(full_with_ent_ms, 2),
            "throughput_mb_s": _throughput_mb_s(fix.size_bytes, full_with_ent_ms),
        }
    return out


def run_size_comparison(
    out_dir: Path,
    *,
    size_bytes: int = DEFAULT_IMAGE_SIZE,
    trials: int = 200,
    keep_images: bool = False,
    quantify_distributions: bool = True,
    sampling_policy: str = VERIFY_POLICY_CAPACITY_AWARE,
) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    img_dir = out_dir / "images"
    img_dir.mkdir(parents=True, exist_ok=True)
    size_label = _format_size_label(size_bytes)

    results: list[dict] = []
    threshold_curve: list[dict] = []
    legacy_threshold_curve: list[dict] = []
    block_stats: dict[str, dict] = {}
    default_chunk_sampling: dict | None = None
    policy_comparison: dict | None = None

    for case_name, builder in _fixture_specs(img_dir, size_bytes):
        print(f"[{size_label}] building & evaluating {case_name}...", flush=True)
        fix = builder()
        try:
            row = _evaluate_fixture(fix, out_dir, sampling_policy=sampling_policy)
            results.append(row)
            if case_name == "clean_control_wiped":
                default_chunk_sampling = _measure_default_chunk_sampling(fix)
                policy_comparison = _measure_policy_comparison(fix)
            if quantify_distributions and case_name in (
                "encrypted_residue",
                "clean_control_wiped",
                "positive_control_unwiped",
            ):
                block_stats[case_name] = _quantify_block_distributions(fix.image_path, DEFAULT_BLOCK_SIZE)
            if case_name in CURVE_CASES:
                curve_pt = {
                    "case": case_name,
                    **_run_sampling_trials(fix, trials, sampling_policy=sampling_policy),
                }
                threshold_curve.append(curve_pt)
                if size_bytes >= 2 * 1024 * 1024 * 1024 or sampling_policy != VERIFY_POLICY_LEGACY_CAPPED:
                    # Also collect legacy_capped curve at 2 GiB (or when requested) for direct comparison
                    if size_bytes == 2 * 1024 * 1024 * 1024:
                        legacy_pt = {
                            "case": case_name,
                            **_run_sampling_trials(fix, trials, sampling_policy=VERIFY_POLICY_LEGACY_CAPPED),
                        }
                        legacy_threshold_curve.append(legacy_pt)
        finally:
            if not keep_images:
                Path(fix.image_path).unlink(missing_ok=True)

    return {
        "size_bytes": size_bytes,
        "size_label": size_label,
        "sampling_policy": sampling_policy,
        "total_blocks": size_bytes // DEFAULT_BLOCK_SIZE,
        "default_chunk_sampling": default_chunk_sampling,
        "policy_comparison": policy_comparison,
        "throughput_summary": _summarize_throughput(results),
        "results": results,
        "encrypted_residue_quantification": block_stats,
        "detection_threshold_curve": threshold_curve,
        "legacy_detection_threshold_curve": legacy_threshold_curve,
    }


def run_comparison(
    out_dir: Path,
    *,
    sizes: tuple[int, ...] | list[int] = DEFAULT_SIZES,
    trials: int = 200,
    keep_images: bool = False,
    quantify_all_sizes: bool = False,
) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    size_runs = [
        run_size_comparison(
            out_dir,
            size_bytes=sz,
            trials=trials,
            keep_images=keep_images,
            quantify_distributions=(quantify_all_sizes or sz == DEFAULT_IMAGE_SIZE),
        )
        for sz in sizes
    ]

    coverage_table = [
        {
            "policy": policy_label,
            "total_blocks": plan.total_blocks,
            "sampled_blocks": plan.sample_count,
            "sampled_fraction": plan.sample_count / plan.total_blocks,
            "upper_bound_fraction": b.upper_bound_fraction,
            "upper_bound_pct": round(b.upper_bound_fraction * 100.0, 3),
            "upper_bound_blocks": b.upper_bound_blocks,
            "full_verification": b.full_verification,
            "statement": b.statement,
        }
        for policy_label, sz, bsz, pol in [
            ("legacy_capped (16 MiB @ 4 KiB)", 16 * 1024**2, 4096, VERIFY_POLICY_LEGACY_CAPPED),
            ("legacy_capped (512 MiB @ 4 KiB)", 512 * 1024**2, 4096, VERIFY_POLICY_LEGACY_CAPPED),
            ("legacy_capped (2 GiB @ 4 KiB)", 2 * 1024**3, 4096, VERIFY_POLICY_LEGACY_CAPPED),
            ("legacy_capped (256 GiB @ 4 KiB)", 256 * 1024**3, 4096, VERIFY_POLICY_LEGACY_CAPPED),
            ("legacy_capped (1 TB @ 4 KiB)", 1000**4, 4096, VERIFY_POLICY_LEGACY_CAPPED),
            ("capacity_aware (16 MiB @ 4 KiB)", 16 * 1024**2, 4096, VERIFY_POLICY_CAPACITY_AWARE),
            ("capacity_aware (512 MiB @ 4 KiB)", 512 * 1024**2, 4096, VERIFY_POLICY_CAPACITY_AWARE),
            ("capacity_aware (2 GiB @ 4 KiB)", 2 * 1024**3, 4096, VERIFY_POLICY_CAPACITY_AWARE),
            ("capacity_aware (256 GiB @ 4 KiB)", 256 * 1024**3, 4096, VERIFY_POLICY_CAPACITY_AWARE),
            ("capacity_aware (1 TB @ 4 KiB)", 1000**4, 4096, VERIFY_POLICY_CAPACITY_AWARE),
            ("capacity_aware (2 GiB @ 4 MiB)", 2 * 1024**3, CHUNK_SIZE, VERIFY_POLICY_CAPACITY_AWARE),
            ("full (16 MiB @ 4 KiB)", 16 * 1024**2, 4096, "full"),
        ]
        for plan in [resolve_sampling_plan(sz, bsz, sampling_policy=pol)]
        for b in [compute_coverage_bound(plan.total_blocks, plan.sample_count, hits=0, confidence=0.95)]
    ]

    payload = {
        "environment": {
            "platform": platform.platform(),
            "python_version": platform.python_version(),
            "block_size_bytes": DEFAULT_BLOCK_SIZE,
            "default_chunk_size_bytes": CHUNK_SIZE,
            "rng_seed_single_run": 0,
            "monte_carlo_trials": trials,
            "sizes_bytes": list(sizes),
        },
        "sizes": size_runs,
        "coverage_bounds": coverage_table,
    }
    (out_dir / "comparison_results.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


def format_markdown(payload: dict) -> str:
    lines: list[str] = []
    for run in payload["sizes"]:
        size_label = run["size_label"]
        ts = run["throughput_summary"]
        m1_frac = ts["method1_sampled_entropy"]["sampled_fraction"] * 100.0
        m2_frac = ts["method2_exact_sampled"]["sampled_fraction"] * 100.0
        lines.extend([
            f"### Verification Method Comparison ({size_label}, 4 KiB blocks, n={run['total_blocks']:,})",
            "",
            f"| Case | Surviving | M1 Entropy ({m1_frac:.3f}%) | M2 Exact ({m2_frac:.3f}%) | M2 Exact (100%) | M3 Recovery (pytsk3 / PhotoRec, early-exit on clean/headerless) | Disagreement |",
            "|---|---:|---|---|---|---|---|",
        ])
        for row in run["results"]:
            m1 = row["method1_sampled_entropy"]
            m2s = row["method2_exact_sampled"]
            m2f = row["method2_exact_full"]
            m3 = row["method3_recovery_scan"]
            pe = m3["per_engine"]
            tsk_c = pe.get("pytsk3", {}).get("candidates_found", 0)
            pr_c = pe.get("photorec", {}).get("candidates_found", 0)
            dis_flag = "YES" if any(row["disagreements"].values()) else "no"
            lines.append(
                f"| `{row['case']}` | {row['surviving_fraction'] * 100:.4f}% "
                f"| {m1['verdict']} ({m1['time_ms']:.1f} ms) "
                f"| {m2s['verdict']} ({m2s['time_ms']:.1f} ms) "
                f"| {m2f['verdict']} ({m2f['time_ms']:.1f} ms, {m2f['throughput_mb_s']:.1f} MB/s) "
                f"| {m3['verdict']} ({tsk_c} / {pr_c}, {m3['time_ms']:.0f} ms, {m3['throughput_mb_s']:.1f} MB/s) "
                f"| {dis_flag} |"
            )

        lines.extend([
            "",
            f"### Detection-Threshold Curve ({size_label}, {run['detection_threshold_curve'][0]['trials']} trials)",
            "",
            "| Case | Dirty Blocks | Surviving | Sampled Fraction | M1/M2 Empirical | Analytical | M2 Full | M3 PhotoRec | M3 pytsk3 |",
            "|---|---:|---:|---:|---:|---:|---|---|---|",
        ])
        res_map = {r["case"]: r for r in run["results"]}
        for item in run["detection_threshold_curve"]:
            r = res_map[item["case"]]
            pe = r["method3_recovery_scan"]["per_engine"]
            lines.append(
                f"| `{item['case']}` | {item['dirty_blocks']}/{item['total_blocks']} "
                f"| {item['surviving_fraction'] * 100:.4f}% "
                f"| {item['sampled_fraction'] * 100:.3f}% ({item['sample_count']} blks) "
                f"| {item['m2_exact_sampled_detected']}/{item['trials']} ({item['m2_exact_sampled_detection_rate'] * 100:.1f}%) "
                f"| {item['analytical_detection_prob'] * 100:.1f}% "
                f"| {r['method2_exact_full']['verdict']} "
                f"| {pe.get('photorec', {}).get('candidates_found', 0)} "
                f"| {pe.get('pytsk3', {}).get('candidates_found', 0)} |"
            )
        lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compare post-erase verification methods.")
    parser.add_argument("--out-dir", type=Path, default=None, help="Output directory for JSON and scan artifacts.")
    parser.add_argument("--trials", type=int, default=200, help="Monte Carlo trials per sampling curve point.")
    parser.add_argument(
        "--sizes",
        type=str,
        default="16M,512M,2G",
        help="Comma-separated image sizes (e.g. 16M,512M,2G).",
    )
    parser.add_argument("--keep-images", action="store_true", help="Keep generated disk images.")
    parser.add_argument(
        "--quantify-all-sizes",
        action="store_true",
        help="Run per-block entropy/chi-square stats on all sizes (default: 16 MiB only).",
    )
    args = parser.parse_args(argv)
    sizes = [parse_size_arg(part) for part in args.sizes.split(",") if part.strip()]

    if args.out_dir is None:
        with tempfile.TemporaryDirectory(prefix="vera_compare_") as tmp:
            payload = run_comparison(
                Path(tmp),
                sizes=sizes,
                trials=args.trials,
                keep_images=False,
                quantify_all_sizes=args.quantify_all_sizes,
            )
            print(format_markdown(payload))
    else:
        payload = run_comparison(
            args.out_dir,
            sizes=sizes,
            trials=args.trials,
            keep_images=args.keep_images,
            quantify_all_sizes=args.quantify_all_sizes,
        )
        md = format_markdown(payload)
        (args.out_dir / "comparison_results.md").write_text(md + "\n", encoding="utf-8")
        print(md)
        print(f"\nJSON written to: {args.out_dir / 'comparison_results.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
