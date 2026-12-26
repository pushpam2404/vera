"""Measure PhotoRec's false-positive carving rate on random AES-CTR keystream images.

Generates N independent 16 MiB images filled with fresh 32-byte-seeded AES-CTR
keystream (matching the random pass in `app/core/erasure/drive_eraser.py`), runs
`PhotoRecEngine` on each the same way `scan_service.py` does, and reports:
  - How many images produced >= 1 carved candidate (false-positive rate)
  - A 95% Wilson score confidence interval
  - Breakdown of carved file types and sizes

Usage:
    .venv/bin/python -m scripts.experiments.photorec_random_fp
    .venv/bin/python -m scripts.experiments.photorec_random_fp --trials 100
"""
from __future__ import annotations

import argparse
import json
import math
import os
import platform
import shutil
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

from app.config.constants import CHUNK_SIZE
from app.core.erasure.keystream import keystream_with_algorithm
from app.core.recovery.photorec_engine import PhotoRecEngine, photorec_binary

DEFAULT_TRIALS = 100
DEFAULT_SIZE_MIB = 16
_WILSON_Z_95 = 1.959963984540054


def wilson_ci_95(successes: int, trials: int) -> tuple[float, float]:
    """Return the 95% Wilson score confidence interval (lower, upper) in [0, 1]."""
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


def _write_aes_ctr_image(path: Path, size_bytes: int, seed: bytes) -> None:
    written = 0
    with open(path, "wb") as f:
        while written < size_bytes:
            this_chunk = min(CHUNK_SIZE, size_bytes - written)
            chunk, _ = keystream_with_algorithm(
                seed, written, this_chunk, algorithm="aes-ctr"
            )
            f.write(chunk)
            written += this_chunk


def _carved_type_label(suggested_name: str) -> str:
    ext = Path(suggested_name).suffix.lower().lstrip(".")
    return ext or "unknown"


def run_experiment(
    trials: int = DEFAULT_TRIALS,
    size_mib: int = DEFAULT_SIZE_MIB,
    image_dir: Path | None = None,
    log_path: Path | None = None,
) -> dict:
    engine = PhotoRecEngine()
    binary = photorec_binary()
    if not engine.is_available() or binary is None:
        raise RuntimeError("photorec binary is not available on PATH")

    size_bytes = size_mib * 1024 * 1024
    images_with_hits = 0
    total_candidates = 0
    carved_type_counts: Counter[str] = Counter()
    images_with_type: Counter[str] = Counter()
    hit_examples: list[dict] = []
    failed_trials: list[dict] = []

    t_start = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="vera_photorec_fp_") as tmp:
        tmp_dir = Path(tmp)
        img_path = (image_dir or tmp_dir) / "random.img"

        for idx in range(trials):
            seed = os.urandom(32)
            _write_aes_ctr_image(img_path, size_bytes, seed)
            out_dir = tmp_dir / f"out_{idx:04d}"
            t_trial = time.perf_counter()
            try:
                candidates = engine.scan(str(img_path), str(out_dir))
                error = None
            except Exception as exc:  # a failed scan must not count as "no hit"
                candidates, error = [], f"{type(exc).__name__}: {exc}"
            if log_path is not None:
                with open(log_path, "a", encoding="utf-8") as log:
                    log.write(json.dumps({
                        "trial": idx, "size_mib": size_mib, "seed_hex": seed.hex(), "error": error,
                        "seconds": round(time.perf_counter() - t_trial, 2),
                        "candidates": [[c.suggested_name, c.size_bytes] for c in candidates],
                    }) + "\n")
            if error:
                failed_trials.append({"trial": idx, "seed_hex": seed.hex(), "error": error})

            if candidates:
                images_with_hits += 1
                total_candidates += len(candidates)
                types_in_image = set()
                parsed_hits = []
                for cand in candidates:
                    ftype = _carved_type_label(cand.suggested_name)
                    carved_type_counts[ftype] += 1
                    types_in_image.add(ftype)
                    parsed_hits.append(
                        {
                            "suggested_name": cand.suggested_name,
                            "type": ftype,
                            "size_bytes": cand.size_bytes,
                            "source_offset": cand.source_offset,
                        }
                    )
                for ftype in types_in_image:
                    images_with_type[ftype] += 1
                hit_examples.append(
                    {
                        "trial": idx,
                        "seed_hex": seed.hex(),
                        "candidates": parsed_hits,
                    }
                )

            shutil.rmtree(out_dir, ignore_errors=True)

        if image_dir is not None:
            img_path.unlink(missing_ok=True)

    elapsed_s = time.perf_counter() - t_start
    attempted = trials
    trials -= len(failed_trials)
    ci_low, ci_high = wilson_ci_95(images_with_hits, trials)
    rate = images_with_hits / trials if trials > 0 else 0.0

    return {
        "trials": trials,
        "attempted_trials": attempted,
        "failed_trials": failed_trials,
        "image_size_mib": size_mib,
        "image_size_bytes": size_bytes,
        "keystream_algorithm": "aes-ctr",
        "photorec_binary": binary,
        "platform": platform.platform(),
        "machine": platform.machine(),
        "python": platform.python_version(),
        "elapsed_seconds": round(elapsed_s, 2),
        "images_with_hits": images_with_hits,
        "false_positive_rate": rate,
        "wilson_ci_95": [ci_low, ci_high],
        "total_candidates": total_candidates,
        "carved_type_counts": dict(carved_type_counts.most_common()),
        "images_with_type": dict(images_with_type.most_common()),
        "hit_examples": hit_examples,
    }


def _print_report(summary: dict) -> None:
    n = summary["trials"]
    k = summary["images_with_hits"]
    rate_pct = summary["false_positive_rate"] * 100.0
    lo_pct = summary["wilson_ci_95"][0] * 100.0
    hi_pct = summary["wilson_ci_95"][1] * 100.0
    print(f"PhotoRec random-fill false-positive study ({summary['keystream_algorithm']})")
    print(f"Image size: {summary['image_size_mib']} MiB | Trials: {n} | Elapsed: {summary['elapsed_seconds']:.2f} s")
    print(f"Platform: {summary['platform']} ({summary['machine']}) | Python {summary['python']}")
    print(f"PhotoRec: {summary['photorec_binary']}")
    print(
        f"Images with >=1 candidate: {k}/{n} ({rate_pct:.2f}%) "
        f"[95% Wilson CI: {lo_pct:.2f}% - {hi_pct:.2f}%]"
    )
    print(f"Total carved candidates across all trials: {summary['total_candidates']}")
    if summary["carved_type_counts"]:
        print("Carved file types (candidates / images affected):")
        for ftype, count in summary["carved_type_counts"].items():
            img_count = summary["images_with_type"][ftype]
            print(f"  - {ftype}: {count} candidates across {img_count}/{n} images")
    else:
        print("Carved file types: none")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Measure PhotoRec false-positive rate on fresh AES-CTR random-fill images."
    )
    parser.add_argument("--trials", type=int, default=DEFAULT_TRIALS, help="Number of independent images (default: 100)")
    parser.add_argument("--size-mib", type=int, default=DEFAULT_SIZE_MIB, help="Image size in MiB (default: 16)")
    parser.add_argument("--json-out", type=Path, default=None, help="Optional path to write JSON summary")
    parser.add_argument("--image-dir", type=Path, default=None, help="Where to write each image (e.g. a RAM disk)")
    parser.add_argument("--log-jsonl", type=Path, default=None, help="Append one JSON line per trial")
    args = parser.parse_args(argv)

    summary = run_experiment(args.trials, args.size_mib, args.image_dir, args.log_jsonl)
    _print_report(summary)
    if args.json_out is not None:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
