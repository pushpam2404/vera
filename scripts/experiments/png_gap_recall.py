"""Measure recall and false-output rate of PngGapEngine on synthetic disk images.

Generates deterministic raw disk images (4 KiB clusters, AES-CTR random
background) with synthetic PNGs spanning roughly 8 KiB to 1 MiB (noisy and
smooth content, varied dimensions and IDAT chunking), runs ``PngGapEngine``
directly on each image, and measures byte-exact (SHA-256) recall with 95%
Wilson score confidence intervals, false outputs, exceptions, and per-image
scan runtime across controlled conditions:

  1. Single bifragmented PNG, random-byte gap, g in {1, 8, 64, 512} clusters
  2. Single bifragmented PNG, zero-filled gap, g = 8 clusters
  3. Single bifragmented PNG, decoy PNG interior bytes in gap, g = 8 clusters
  4. Five bifragmented PNGs interleaved (pairing confusion), g = 8 clusters
  5. Expected-failure controls (outside design):
       - gap > max_gap_bytes (16 MiB) on a 24 MiB image
       - three fragments (trifragmented PNG)
       - fragment 2 placed before fragment 1
  6. Single contiguous (unfragmented) PNG (expected skip, no duplicate output)

Usage:
    .venv/bin/python -m scripts.experiments.png_gap_recall --trials 200 --out-dir study/png_gap_recall
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime
import hashlib
import json
import math
import os
import platform
import random
import shutil
import statistics
import struct
import subprocess
import sys
import tempfile
import time
import zlib
from pathlib import Path

import numpy as np
import psutil

from app.core.erasure.keystream import keystream_with_algorithm
from app.core.recovery.png_gap_engine import PngGapEngine
from app.core.recovery.reassembly import (
    DEFAULT_MAX_GAP_BYTES,
    DEFAULT_MAX_SPAN_BYTES,
    PNG_HEADER,
    validate_png_bytes,
)
from scripts.experiments.photorec_random_fp import wilson_ci_95

CLUSTER_SIZE = 4096
DEFAULT_IMAGE_BYTES = 16 * 1024 * 1024  # 16 MiB = 4096 clusters
LARGE_GAP_IMAGE_BYTES = 24 * 1024 * 1024  # 24 MiB = 6144 clusters
LARGE_GAP_CLUSTERS = 4160  # 16.25 MiB > DEFAULT_MAX_GAP_BYTES (16 MiB)
DEFAULT_TRIALS = 200
DEFAULT_OUT_DIR = Path("study/png_gap_recall")

MIN_PNG_BYTES = 8500
MAX_PNG_BYTES = 1024 * 1024  # 1 MiB


@dataclass(frozen=True)
class GeneratedPng:
    data: bytes
    sha256: str
    size_bytes: int
    width: int
    height: int
    content_kind: str
    color_type: int
    idat_chunk_count: int


@dataclass(frozen=True)
class PlantedSpec:
    image_bytes: int
    planted_pngs: list[GeneratedPng]
    split_offsets: list[list[int]]
    gap_clusters: int | None
    notes: str


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(tag + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)


def _encode_png(
    pixel_rows: np.ndarray,
    width: int,
    height: int,
    color_type: int,
    *,
    zlib_level: int,
    idat_chunk_size: int | None,
    include_phys: bool,
) -> tuple[bytes, int]:
    compressed = zlib.compress(pixel_rows.tobytes(), level=zlib_level)
    ihdr = _png_chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, color_type, 0, 0, 0))
    ancillary = (
        _png_chunk(b"pHYs", struct.pack(">IIB", 2835, 2835, 1)) if include_phys else b""
    )
    if idat_chunk_size is None:
        idat_parts = [_png_chunk(b"IDAT", compressed)]
    else:
        idat_parts = [
            _png_chunk(b"IDAT", compressed[i : i + idat_chunk_size])
            for i in range(0, len(compressed), idat_chunk_size)
        ]
    png = PNG_HEADER + ihdr + ancillary + b"".join(idat_parts) + _png_chunk(b"IEND", b"")
    return png, len(idat_parts)


def generate_synthetic_png(
    seed_int: int,
    *,
    min_bytes: int = MIN_PNG_BYTES,
    max_bytes: int = MAX_PNG_BYTES,
) -> GeneratedPng:
    """Deterministically generate a valid PNG between `min_bytes` and `max_bytes`."""
    rng = random.Random(seed_int)
    np_rng = np.random.default_rng(seed_int)
    is_noisy = (seed_int % 2) == 0
    content_kind = "noisy" if is_noisy else "smooth"
    target = int(math.exp(rng.uniform(math.log(max(min_bytes, 9000)), math.log(min(max_bytes, 1_020_000)))))

    idat_chunk_choice = rng.choice([None, 8192, 16384, 32768])
    zlib_level = rng.choice([3, 6])
    include_phys = rng.random() < 0.3

    prev_len = target
    for attempt in range(10):
        if is_noisy:
            bpp = rng.choice([1, 3])
            color_type = 0 if bpp == 1 else 2
            px = max(2500, target // bpp)
            aspect = rng.uniform(0.5, 2.0)
            w = max(32, int(math.sqrt(px * aspect)))
            h = max(32, px // w)
            arr = np_rng.integers(0, 256, size=(h, w * bpp), dtype=np.uint8)
        else:
            bpp = 3
            color_type = 2
            pattern = rng.choice(["wave", "grad_dither", "blocks"])
            est_ratio = {"wave": 2.2, "grad_dither": 4.0, "blocks": 8.0}[pattern]
            scale = 1.0 if attempt == 0 else (target / max(1, prev_len)) ** 0.5
            px = max(4096, min(1600 * 1600, int((target * est_ratio / bpp) * scale)))
            aspect = rng.uniform(0.6, 1.7)
            w = max(64, min(1600, int(math.sqrt(px * aspect))))
            h = max(64, min(1600, px // w))
            x = np.arange(w, dtype=np.float32)[None, :]
            y = np.arange(h, dtype=np.float32)[:, None]
            rgb = np.empty((h, w, 3), dtype=np.uint8)
            if pattern == "wave":
                f1 = rng.uniform(5.0, 25.0)
                f2 = rng.uniform(5.0, 25.0)
                v = 127.5 + 127.0 * np.sin(x / f1 + y / f2) * np.cos((x - y) / (f1 + 3.0))
                v_u8 = v.astype(np.uint8)
                rgb[:, :, 0] = v_u8
                rgb[:, :, 1] = ((v + x * 0.5) % 256).astype(np.uint8)
                rgb[:, :, 2] = 255 - v_u8
            elif pattern == "grad_dither":
                g0 = x * 255.0 / max(1, w - 1) + y * 64.0 / max(1, h - 1)
                g1 = y * 255.0 / max(1, h - 1)
                g2 = (x + y) * 127.0 / max(1, w + h)
                dither = np_rng.integers(0, 4, size=(h, w), dtype=np.uint8)
                rgb[:, :, 0] = g0.astype(np.uint8) + dither
                rgb[:, :, 1] = g1.astype(np.uint8) + dither
                rgb[:, :, 2] = g2.astype(np.uint8)
            else:
                bs = rng.choice([4, 8, 16])
                bx = (np.arange(w, dtype=np.int32) // bs)[None, :]
                by = (np.arange(h, dtype=np.int32) // bs)[:, None]
                rgb[:, :, 0] = ((bx * 37 + by * 53) & 0xFF).astype(np.uint8)
                rgb[:, :, 1] = ((bx * 19 ^ by * 29) & 0xFF).astype(np.uint8)
                rgb[:, :, 2] = (((bx + by) * 13) & 0xFF).astype(np.uint8)
            arr = rgb.reshape(h, w * 3)

        rows = np.zeros((h, 1 + w * bpp), dtype=np.uint8)
        rows[:, 1:] = arr
        png, idat_count = _encode_png(
            rows,
            w,
            h,
            color_type,
            zlib_level=zlib_level,
            idat_chunk_size=idat_chunk_choice,
            include_phys=include_phys,
        )
        prev_len = len(png)
        if min_bytes <= prev_len <= max_bytes:
            if not validate_png_bytes(png):
                raise RuntimeError(f"Generated invalid PNG for seed_int={seed_int}")
            return GeneratedPng(
                data=png,
                sha256=hashlib.sha256(png).hexdigest(),
                size_bytes=prev_len,
                width=w,
                height=h,
                content_kind=content_kind,
                color_type=color_type,
                idat_chunk_count=idat_count,
            )
        if prev_len < min_bytes:
            target = max(target, int(min_bytes * 1.25))
        elif prev_len > max_bytes:
            target = min(target, int(max_bytes * 0.8))

    # Deterministic fallback if smooth pattern compression missed bounds after retries.
    bpp = 3
    color_type = 2
    clamped_target = max(min_bytes + 512, min(max_bytes - 4096, target))
    px = max(3000, clamped_target // bpp)
    w = max(48, int(math.sqrt(px)))
    h = max(48, min(px // w, (max_bytes - 2048) // (1 + w * bpp)))
    rows = np.zeros((h, 1 + w * bpp), dtype=np.uint8)
    rows[:, 1:] = np_rng.integers(0, 256, size=(h, w * bpp), dtype=np.uint8)
    png, idat_count = _encode_png(
        rows,
        w,
        h,
        color_type,
        zlib_level=6,
        idat_chunk_size=idat_chunk_choice,
        include_phys=include_phys,
    )
    if not (min_bytes <= len(png) <= max_bytes) or not validate_png_bytes(png):
        raise RuntimeError(f"PNG fallback out of bounds ({len(png)} bytes) for seed_int={seed_int}")
    return GeneratedPng(
        data=png,
        sha256=hashlib.sha256(png).hexdigest(),
        size_bytes=len(png),
        width=w,
        height=h,
        content_kind="noisy_fallback",
        color_type=color_type,
        idat_chunk_count=idat_count,
    )


def _background_bytes(condition: str, seed: int, size_bytes: int) -> bytearray:
    bg_seed = hashlib.sha256(f"vera-png-gap-bg:{condition}:{seed}".encode("utf-8")).digest()
    raw, algo = keystream_with_algorithm(bg_seed, 0, size_bytes, algorithm="aes-ctr")
    if algo != "aes-ctr":
        raise RuntimeError(f"Expected aes-ctr keystream, got {algo}")
    return bytearray(raw)


def _clusters_for(num_bytes: int) -> int:
    return (num_bytes + CLUSTER_SIZE - 1) // CLUSTER_SIZE


def _pick_split_offsets(png_len: int, count: int, rng: random.Random) -> list[int]:
    boundaries = list(range(CLUSTER_SIZE, png_len, CLUSTER_SIZE))
    if len(boundaries) < count:
        raise ValueError(f"PNG of {png_len} bytes has only {len(boundaries)} interior boundaries (< {count})")
    return sorted(rng.sample(boundaries, count))


def _plant_single_bifragmented(
    img: bytearray,
    png: GeneratedPng,
    *,
    gap_clusters: int,
    rng: random.Random,
    gap_fill: bytes | None = None,
) -> tuple[int, int]:
    """Plant a single bifragmented PNG into `img` and return `(split_offset, start_cluster)`."""
    (split_off,) = _pick_split_offsets(png.size_bytes, 1, rng)
    frag1 = png.data[:split_off]
    frag2 = png.data[split_off:]
    f1_clusters = split_off // CLUSTER_SIZE
    f2_clusters = _clusters_for(len(frag2))
    total_clusters = len(img) // CLUSTER_SIZE
    needed = f1_clusters + gap_clusters + f2_clusters
    if needed > total_clusters:
        raise ValueError(f"Image too small: needed {needed} clusters, have {total_clusters}")

    start_cluster = rng.randint(0, total_clusters - needed)
    f1_byte = start_cluster * CLUSTER_SIZE
    gap_byte = (start_cluster + f1_clusters) * CLUSTER_SIZE
    f2_byte = (start_cluster + f1_clusters + gap_clusters) * CLUSTER_SIZE

    img[f1_byte : f1_byte + len(frag1)] = frag1
    if gap_fill is not None:
        expected_gap_bytes = gap_clusters * CLUSTER_SIZE
        if len(gap_fill) != expected_gap_bytes:
            raise ValueError(f"gap_fill must be {expected_gap_bytes} bytes, got {len(gap_fill)}")
        img[gap_byte : gap_byte + expected_gap_bytes] = gap_fill
    img[f2_byte : f2_byte + len(frag2)] = frag2
    return split_off, start_cluster


def _build_trial_image(condition: str, seed: int, image_path: Path) -> PlantedSpec:
    rng = random.Random(f"{condition}:{seed}")

    if condition in (
        "cond1_random_g1",
        "cond1_random_g8",
        "cond1_random_g64",
        "cond1_random_g512",
    ):
        gap_clusters = int(condition.rsplit("_g", 1)[1])
        img = _background_bytes(condition, seed, DEFAULT_IMAGE_BYTES)
        png = generate_synthetic_png(seed * 10)
        split_off, _ = _plant_single_bifragmented(img, png, gap_clusters=gap_clusters, rng=rng)
        image_path.write_bytes(img)
        return PlantedSpec(
            image_bytes=DEFAULT_IMAGE_BYTES,
            planted_pngs=[png],
            split_offsets=[[split_off]],
            gap_clusters=gap_clusters,
            notes=f"Single bifragmented PNG, random AES-CTR gap of {gap_clusters} clusters.",
        )

    if condition == "cond2_zeros_g8":
        gap_clusters = 8
        img = _background_bytes(condition, seed, DEFAULT_IMAGE_BYTES)
        png = generate_synthetic_png(seed * 10)
        split_off, _ = _plant_single_bifragmented(
            img,
            png,
            gap_clusters=gap_clusters,
            rng=rng,
            gap_fill=b"\x00" * (gap_clusters * CLUSTER_SIZE),
        )
        image_path.write_bytes(img)
        return PlantedSpec(
            image_bytes=DEFAULT_IMAGE_BYTES,
            planted_pngs=[png],
            split_offsets=[[split_off]],
            gap_clusters=gap_clusters,
            notes="Single bifragmented PNG, zero-filled gap of 8 clusters.",
        )

    if condition == "cond3_decoy_g8":
        gap_clusters = 8
        gap_bytes = gap_clusters * CLUSTER_SIZE
        img = _background_bytes(condition, seed, DEFAULT_IMAGE_BYTES)
        png = generate_synthetic_png(seed * 10)
        # Generate a second distinct PNG strictly larger than 8 + gap_bytes + 12
        decoy = generate_synthetic_png(
            seed * 10 + 9,
            min_bytes=gap_bytes + 8192,
            max_bytes=MAX_PNG_BYTES,
        )
        max_interior_start = decoy.size_bytes - 12 - gap_bytes
        decoy_off = rng.randint(8, max_interior_start)
        decoy_slice = decoy.data[decoy_off : decoy_off + gap_bytes]
        split_off, _ = _plant_single_bifragmented(
            img,
            png,
            gap_clusters=gap_clusters,
            rng=rng,
            gap_fill=decoy_slice,
        )
        image_path.write_bytes(img)
        return PlantedSpec(
            image_bytes=DEFAULT_IMAGE_BYTES,
            planted_pngs=[png],
            split_offsets=[[split_off]],
            gap_clusters=gap_clusters,
            notes="Single bifragmented PNG, gap filled with 32 KiB interior slice of a distinct decoy PNG.",
        )

    if condition == "cond4_interleaved_5pngs_g8":
        gap_clusters = 8
        img = _background_bytes(condition, seed, DEFAULT_IMAGE_BYTES)
        pngs = [generate_synthetic_png(seed * 10 + slot) for slot in range(5)]
        splits = [_pick_split_offsets(p.size_bytes, 1, rng)[0] for p in pngs]
        perm = list(range(5))
        rng.shuffle(perm)

        # Layout: frag1[0..4] followed by shuffled frag2[perm[0..4]], each separated by g=8 clusters.
        fragments: list[bytes] = []
        for idx, p in enumerate(pngs):
            fragments.append(p.data[: splits[idx]])
        for idx in perm:
            fragments.append(pngs[idx].data[splits[idx] :])

        needed_clusters = sum(_clusters_for(len(frag)) for frag in fragments) + (len(fragments) - 1) * gap_clusters
        total_clusters = len(img) // CLUSTER_SIZE
        if needed_clusters > total_clusters:
            raise ValueError(f"Interleaved layout needs {needed_clusters} clusters > {total_clusters}")

        cursor_cluster = rng.randint(0, total_clusters - needed_clusters)
        for frag_idx, frag in enumerate(fragments):
            off = cursor_cluster * CLUSTER_SIZE
            img[off : off + len(frag)] = frag
            cursor_cluster += _clusters_for(len(frag))
            if frag_idx < len(fragments) - 1:
                cursor_cluster += gap_clusters

        image_path.write_bytes(img)
        return PlantedSpec(
            image_bytes=DEFAULT_IMAGE_BYTES,
            planted_pngs=pngs,
            split_offsets=[[s] for s in splits],
            gap_clusters=gap_clusters,
            notes="Five bifragmented PNGs: all 5 frag1s then shuffled 5 frag2s, 8-cluster gaps between fragments.",
        )

    if condition == "cond5a_gap_gt_16mib":
        img = _background_bytes(condition, seed, LARGE_GAP_IMAGE_BYTES)
        png = generate_synthetic_png(seed * 10)
        split_off, _ = _plant_single_bifragmented(
            img, png, gap_clusters=LARGE_GAP_CLUSTERS, rng=rng
        )
        image_path.write_bytes(img)
        return PlantedSpec(
            image_bytes=LARGE_GAP_IMAGE_BYTES,
            planted_pngs=[png],
            split_offsets=[[split_off]],
            gap_clusters=LARGE_GAP_CLUSTERS,
            notes=(
                f"Expected-failure control: gap={LARGE_GAP_CLUSTERS} clusters "
                f"({LARGE_GAP_CLUSTERS * CLUSTER_SIZE / (1024**2):.2f} MiB > max_gap_bytes=16 MiB) "
                f"inside 24 MiB image (span <= {DEFAULT_MAX_SPAN_BYTES // (1024**2)} MiB)."
            ),
        )

    if condition == "cond5b_three_fragments":
        gap_clusters = 8
        img = _background_bytes(condition, seed, DEFAULT_IMAGE_BYTES)
        png = generate_synthetic_png(seed * 10)
        s1, s2 = _pick_split_offsets(png.size_bytes, 2, rng)
        f1, f2, f3 = png.data[:s1], png.data[s1:s2], png.data[s2:]
        c1, c2, c3 = _clusters_for(len(f1)), _clusters_for(len(f2)), _clusters_for(len(f3))
        total_clusters = len(img) // CLUSTER_SIZE
        needed = c1 + gap_clusters + c2 + gap_clusters + c3
        start_c = rng.randint(0, total_clusters - needed)
        o1 = start_c * CLUSTER_SIZE
        o2 = (start_c + c1 + gap_clusters) * CLUSTER_SIZE
        o3 = (start_c + c1 + gap_clusters + c2 + gap_clusters) * CLUSTER_SIZE
        img[o1 : o1 + len(f1)] = f1
        img[o2 : o2 + len(f2)] = f2
        img[o3 : o3 + len(f3)] = f3
        image_path.write_bytes(img)
        return PlantedSpec(
            image_bytes=DEFAULT_IMAGE_BYTES,
            planted_pngs=[png],
            split_offsets=[[s1, s2]],
            gap_clusters=gap_clusters,
            notes="Expected-failure control: PNG split into 3 cluster-aligned fragments with two 8-cluster gaps.",
        )

    if condition == "cond5c_frag2_before_frag1":
        gap_clusters = 8
        img = _background_bytes(condition, seed, DEFAULT_IMAGE_BYTES)
        png = generate_synthetic_png(seed * 10)
        (split_off,) = _pick_split_offsets(png.size_bytes, 1, rng)
        f1, f2 = png.data[:split_off], png.data[split_off:]
        c1, c2 = _clusters_for(len(f1)), _clusters_for(len(f2))
        total_clusters = len(img) // CLUSTER_SIZE
        needed = c2 + gap_clusters + c1
        start_c = rng.randint(0, total_clusters - needed)
        o2 = start_c * CLUSTER_SIZE
        o1 = (start_c + c2 + gap_clusters) * CLUSTER_SIZE
        img[o2 : o2 + len(f2)] = f2
        img[o1 : o1 + len(f1)] = f1
        image_path.write_bytes(img)
        return PlantedSpec(
            image_bytes=DEFAULT_IMAGE_BYTES,
            planted_pngs=[png],
            split_offsets=[[split_off]],
            gap_clusters=gap_clusters,
            notes="Expected-failure control: fragment 2 placed before fragment 1 with an 8-cluster gap.",
        )

    if condition == "cond6_contiguous":
        img = _background_bytes(condition, seed, DEFAULT_IMAGE_BYTES)
        png = generate_synthetic_png(seed * 10)
        needed = _clusters_for(png.size_bytes)
        total_clusters = len(img) // CLUSTER_SIZE
        start_c = rng.randint(0, total_clusters - needed)
        off = start_c * CLUSTER_SIZE
        img[off : off + png.size_bytes] = png.data
        image_path.write_bytes(img)
        return PlantedSpec(
            image_bytes=DEFAULT_IMAGE_BYTES,
            planted_pngs=[png],
            split_offsets=[[]],
            gap_clusters=0,
            notes="Contiguous unfragmented PNG control (PngGapEngine must skip it with 0 outputs).",
        )

    raise ValueError(f"Unknown condition: {condition}")


CONDITIONS: tuple[tuple[str, str, str], ...] = (
    ("cond1_random_g1", "1a. Bifragmented, random gap (g=1 cluster / 4 KiB)", "recall"),
    ("cond1_random_g8", "1b. Bifragmented, random gap (g=8 clusters / 32 KiB)", "recall"),
    ("cond1_random_g64", "1c. Bifragmented, random gap (g=64 clusters / 256 KiB)", "recall"),
    ("cond1_random_g512", "1d. Bifragmented, random gap (g=512 clusters / 2 MiB)", "recall"),
    ("cond2_zeros_g8", "2. Bifragmented, zero gap (g=8 clusters / 32 KiB)", "recall"),
    ("cond3_decoy_g8", "3. Bifragmented, decoy PNG interior gap (g=8 clusters / 32 KiB)", "recall"),
    ("cond4_interleaved_5pngs_g8", "4. Five interleaved bifragmented PNGs (g=8 clusters)", "recall"),
    ("cond5a_gap_gt_16mib", "5a. Expected failure: gap > 16 MiB (g=4160 clusters / 16.25 MiB)", "expected_failure"),
    ("cond5b_three_fragments", "5b. Expected failure: three fragments (g=8 clusters each)", "expected_failure"),
    ("cond5c_frag2_before_frag1", "5c. Expected failure: frag2 before frag1 (g=8 clusters)", "expected_failure"),
    ("cond6_contiguous", "6. Contiguous PNG control (expected skip, no duplicate)", "contiguous_skip"),
)


def _cpu_brand() -> str:
    try:
        if sys.platform == "darwin":
            out = subprocess.check_output(
                ["sysctl", "-n", "machdep.cpu.brand_string"],
                text=True,
                stderr=subprocess.DEVNULL,
            ).strip()
            if out:
                return out
    except Exception:
        pass
    return platform.processor() or platform.machine()


def _collect_host_info() -> dict:
    return {
        "date": datetime.now().astimezone().isoformat(timespec="seconds"),
        "platform": platform.platform(),
        "machine": platform.machine(),
        "cpu": _cpu_brand(),
        "cpu_count_logical": os.cpu_count(),
        "total_ram_gib": round(psutil.virtual_memory().total / (1024**3), 2),
        "python_version": platform.python_version(),
        "numpy_version": np.__version__,
    }


def _summarize_png_population(records: list[dict]) -> dict:
    if not records:
        return {}
    sizes = sorted(r["size_bytes"] for r in records)
    n = len(sizes)

    def _pct(p: float) -> int:
        idx = min(n - 1, max(0, int(round(p * (n - 1)))))
        return sizes[idx]

    noisy_n = sum(1 for r in records if r["content_kind"].startswith("noisy"))
    smooth_n = n - noisy_n
    return {
        "unique_png_count": n,
        "noisy_count": noisy_n,
        "smooth_count": smooth_n,
        "min_bytes": sizes[0],
        "p10_bytes": _pct(0.10),
        "p25_bytes": _pct(0.25),
        "median_bytes": _pct(0.50),
        "p75_bytes": _pct(0.75),
        "p90_bytes": _pct(0.90),
        "max_bytes": sizes[-1],
    }


def run_study(*, trials: int = DEFAULT_TRIALS, out_dir: Path = DEFAULT_OUT_DIR) -> dict:
    if trials <= 0:
        raise ValueError(f"trials must be positive, got {trials}")

    out_dir.mkdir(parents=True, exist_ok=True)
    host = _collect_host_info()
    engine = PngGapEngine()
    engine_config = {
        "name": engine.name,
        "cluster_sizes": list(engine._cluster_sizes),
        "max_gap_bytes": engine.max_gap_bytes,
        "max_span_bytes": engine.max_span_bytes,
        "max_candidates": engine.max_candidates,
        "max_pairs": engine.max_pairs,
        "chunk_size_bytes": engine.chunk_size,
    }

    t_all_start = time.perf_counter()
    condition_summaries: list[dict] = []
    seen_pngs: dict[str, dict] = {}

    with tempfile.TemporaryDirectory(prefix="vera_png_gap_recall_") as tmp:
        tmp_dir = Path(tmp)
        img_path = tmp_dir / "trial.img"

        for cond_id, cond_label, cond_kind in CONDITIONS:
            print(f"Running {cond_label} ({trials} trials)...", flush=True)
            t_cond_start = time.perf_counter()

            planted_total = 0
            recovered_exact_total = 0
            false_outputs_total = 0
            duplicate_outputs_total = 0
            images_with_false_output = 0
            images_with_unexpected_output = 0
            runtimes_ms: list[float] = []
            exceptions: list[dict] = []
            trial_records: list[dict] = []
            missed_seeds: list[dict] = []

            for seed in range(trials):
                spec = _build_trial_image(cond_id, seed, img_path)
                for p in spec.planted_pngs:
                    seen_pngs.setdefault(
                        p.sha256,
                        {
                            "sha256": p.sha256,
                            "size_bytes": p.size_bytes,
                            "width": p.width,
                            "height": p.height,
                            "content_kind": p.content_kind,
                            "color_type": p.color_type,
                            "idat_chunk_count": p.idat_chunk_count,
                        },
                    )

                scan_out = tmp_dir / "scan_out"
                if scan_out.exists():
                    shutil.rmtree(scan_out, ignore_errors=True)

                planted_total += len(spec.planted_pngs)
                planted_hashes = [p.sha256 for p in spec.planted_pngs]
                planted_set = set(planted_hashes)

                t0 = time.perf_counter()
                try:
                    cands = engine.scan(str(img_path), str(scan_out))
                    elapsed_ms = (time.perf_counter() - t0) * 1000.0
                    exc_info = None
                except Exception as exc:
                    elapsed_ms = (time.perf_counter() - t0) * 1000.0
                    cands = []
                    exc_info = {"seed": seed, "error_type": type(exc).__name__, "message": str(exc)}
                    exceptions.append(exc_info)

                runtimes_ms.append(elapsed_ms)

                matched_hashes: set[str] = set()
                trial_false = 0
                trial_dup = 0
                output_details: list[dict] = []

                for cand in cands:
                    out_bytes = Path(cand.recovered_path).read_bytes()
                    out_sha = hashlib.sha256(out_bytes).hexdigest()
                    if out_sha in planted_set:
                        if out_sha not in matched_hashes:
                            matched_hashes.add(out_sha)
                        else:
                            trial_dup += 1
                    else:
                        trial_false += 1
                    output_details.append(
                        {
                            "sha256": out_sha,
                            "size_bytes": len(out_bytes),
                            "source_offset": cand.source_offset,
                            "matched_planted": out_sha in planted_set,
                        }
                    )

                shutil.rmtree(scan_out, ignore_errors=True)

                trial_recovered = len(matched_hashes)
                recovered_exact_total += trial_recovered
                false_outputs_total += trial_false
                duplicate_outputs_total += trial_dup
                if trial_false > 0:
                    images_with_false_output += 1
                if cands:
                    images_with_unexpected_output += 1

                if cond_kind == "recall" and trial_recovered < len(spec.planted_pngs):
                    missed_seeds.append(
                        {
                            "seed": seed,
                            "recovered": trial_recovered,
                            "planted": len(spec.planted_pngs),
                            "planted_sizes": [p.size_bytes for p in spec.planted_pngs],
                            "split_offsets": spec.split_offsets,
                        }
                    )

                trial_records.append(
                    {
                        "seed": seed,
                        "planted": [
                            {
                                "sha256": p.sha256,
                                "size_bytes": p.size_bytes,
                                "width": p.width,
                                "height": p.height,
                                "content_kind": p.content_kind,
                                "split_offsets": spec.split_offsets[i],
                            }
                            for i, p in enumerate(spec.planted_pngs)
                        ],
                        "recovered_exact": trial_recovered,
                        "false_outputs": trial_false,
                        "duplicate_outputs": trial_dup,
                        "outputs": output_details,
                        "runtime_ms": round(elapsed_ms, 3),
                        "exception": exc_info,
                    }
                )

            ci_low, ci_high = wilson_ci_95(recovered_exact_total, planted_total)
            cond_elapsed_s = time.perf_counter() - t_cond_start
            skipped_trials = (trials - images_with_unexpected_output) if cond_kind == "contiguous_skip" else None

            summary = {
                "condition_id": cond_id,
                "label": cond_label,
                "kind": cond_kind,
                "trials": trials,
                "seed_range": f"0..{trials - 1}",
                "image_size_bytes": LARGE_GAP_IMAGE_BYTES if cond_id == "cond5a_gap_gt_16mib" else DEFAULT_IMAGE_BYTES,
                "gap_clusters": spec.gap_clusters,
                "planted_total": planted_total,
                "recovered_exact": recovered_exact_total,
                "recall": recovered_exact_total / planted_total if planted_total else 0.0,
                "wilson_ci_95": [ci_low, ci_high],
                "skipped_trials": skipped_trials,
                "false_outputs_total": false_outputs_total,
                "false_outputs_per_image": false_outputs_total / trials,
                "images_with_false_output": images_with_false_output,
                "duplicate_outputs_total": duplicate_outputs_total,
                "runtime_ms": {
                    "min": round(min(runtimes_ms), 3),
                    "median": round(statistics.median(runtimes_ms), 3),
                    "mean": round(statistics.mean(runtimes_ms), 3),
                    "max": round(max(runtimes_ms), 3),
                },
                "condition_wall_time_s": round(cond_elapsed_s, 2),
                "exceptions_count": len(exceptions),
                "exceptions": exceptions,
                "missed_seeds": missed_seeds,
                "notes": spec.notes,
                "trials_detail": trial_records,
            }
            condition_summaries.append(summary)
            print(
                f"  -> {recovered_exact_total}/{planted_total} recovered, "
                f"false={false_outputs_total}, dup={duplicate_outputs_total}, "
                f"median={summary['runtime_ms']['median']:.2f} ms, "
                f"max={summary['runtime_ms']['max']:.2f} ms, "
                f"exc={len(exceptions)} ({cond_elapsed_s:.1f} s)",
                flush=True,
            )

    total_wall_s = round(time.perf_counter() - t_all_start, 2)
    payload = {
        "study": "png_gap_engine_recall",
        "host": host,
        "engine": engine_config,
        "trials_per_condition": trials,
        "cluster_size_bytes": CLUSTER_SIZE,
        "total_wall_time_s": total_wall_s,
        "png_population": _summarize_png_population(list(seen_pngs.values())),
        "conditions": condition_summaries,
    }

    json_path = out_dir / "results.json"
    md_path = out_dir / "results.md"
    json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    md_text = format_markdown(payload)
    md_path.write_text(md_text + "\n", encoding="utf-8")
    print(f"\nWrote {json_path} and {md_path} in {total_wall_s:.2f} s.")
    return payload


def format_markdown(payload: dict) -> str:
    host = payload["host"]
    eng = payload["engine"]
    pop = payload["png_population"]
    lines: list[str] = [
        "# PngGapEngine Synthetic Recall & False-Output Study",
        "",
        (
            f"Date: `{host['date']}` | Platform: `{host['platform']}` (`{host['machine']}`) | "
            f"CPU: `{host['cpu']}` ({host['cpu_count_logical']} logical) | "
            f"RAM: `{host['total_ram_gib']} GiB` | Python: `{host['python_version']}` | "
            f"Total wall time: `{payload['total_wall_time_s']:.2f} s`"
        ),
        "",
        (
            f"Engine: `{eng['name']}` (`cluster_sizes={eng['cluster_sizes']}`, "
            f"`max_gap_bytes={eng['max_gap_bytes'] // (1024**2)} MiB`, "
            f"`max_span_bytes={eng['max_span_bytes'] // (1024**2)} MiB`, "
            f"`max_pairs={eng['max_pairs']}`, `max_candidates={eng['max_candidates']}`, "
            f"`chunk_size={eng['chunk_size_bytes'] // (1024**2)} MiB`)."
        ),
        "",
        (
            f"PNG corpus ({pop['unique_png_count']} unique PNGs across seeds `0..{payload['trials_per_condition'] - 1}`: "
            f"{pop['noisy_count']} noisy, {pop['smooth_count']} smooth): "
            f"min `{pop['min_bytes']:,}` B ({pop['min_bytes'] / 1024:.1f} KiB), "
            f"p10 `{pop['p10_bytes']:,}` B ({pop['p10_bytes'] / 1024:.1f} KiB), "
            f"median `{pop['median_bytes']:,}` B ({pop['median_bytes'] / 1024:.1f} KiB), "
            f"p90 `{pop['p90_bytes']:,}` B ({pop['p90_bytes'] / 1024:.1f} KiB), "
            f"max `{pop['max_bytes']:,}` B ({pop['max_bytes'] / 1024:.1f} KiB)."
        ),
        "",
        "| Condition | Trials (Planted) | Recall % [95% Wilson CI] | False outputs (total / imgs>=1) | Median / Max runtime (ms) |",
        "|---|---:|---:|---:|---:|",
    ]

    for c in payload["conditions"]:
        trials = c["trials"]
        planted = c["planted_total"]
        rec = c["recovered_exact"]
        lo_pct = c["wilson_ci_95"][0] * 100.0
        hi_pct = c["wilson_ci_95"][1] * 100.0
        rec_pct = c["recall"] * 100.0

        if c["kind"] == "contiguous_skip":
            skipped = c["skipped_trials"]
            s_lo, s_hi = wilson_ci_95(skipped, trials)
            recall_col = (
                f"Skipped {skipped}/{trials} ({skipped / trials * 100:.1f}% "
                f"[{s_lo * 100:.1f}–{s_hi * 100:.1f}%]); {rec} dup"
            )
        else:
            recall_col = f"{rec}/{planted} ({rec_pct:.2f}% [{lo_pct:.2f}–{hi_pct:.2f}%])"

        false_col = (
            f"{c['false_outputs_total']} "
            f"({c['false_outputs_per_image']:.3f}/img, {c['images_with_false_output']}/{trials} imgs)"
        )
        rt = c["runtime_ms"]
        rt_col = f"{rt['median']:.2f} / {rt['max']:.2f}"
        trials_col = f"{trials} ({planted})"
        lines.append(
            f"| {c['label']} | {trials_col} | {recall_col} | {false_col} | {rt_col} |"
        )

    total_exc = sum(c["exceptions_count"] for c in payload["conditions"])
    lines.extend([
        "",
        f"Engine exceptions across all {sum(c['trials'] for c in payload['conditions'])} image scans: `{total_exc}`.",
    ])

    missed_any = [c for c in payload["conditions"] if c["missed_seeds"]]
    if missed_any:
        lines.extend(["", "## Missed Seeds in Recall Conditions", ""])
        for c in missed_any:
            lines.append(f"- `{c['condition_id']}`: {len(c['missed_seeds'])} missed trial(s): {c['missed_seeds'][:10]}")

    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Measure PngGapEngine recall and false-output rate on synthetic disk images."
    )
    parser.add_argument("--trials", type=int, default=DEFAULT_TRIALS, help="Trials per condition (default: 200)")
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=DEFAULT_OUT_DIR,
        help="Output directory for results.json and results.md (default: study/png_gap_recall)",
    )
    args = parser.parse_args(argv)
    run_study(trials=args.trials, out_dir=args.out_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
