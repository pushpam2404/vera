"""Evaluate VERA's recovery engines and post-wipe verification on standard forensic corpora.

Runs on:
  1. DFRWS 2006 carving challenge (dfrws-2006-challenge.raw, 32 ground-truth files)
  2. NIST CFReDS file-carving graphics images (L0_Graphic.dd .. L5_Graphic.dd)

For each image:
  A) Positive control (unwiped): run VERA's default recovery scan (pytsk3, PhotoRec,
     PngGapEngine; bulk_extractor logged only), match recovered files against ground
     truth (exact, complete+extra, partial >=512 B prefix, unmatched), and report
     recall with Wilson 95% CIs by engine, union, file type, and contiguous vs fragmented.
  B) Negative control (wiped copy): copy image, wipe with VERA's single-pass random
     (aes-ctr) using a fixed recorded seed, and run M1 (sampled entropy), M2s (sampled
     exact), M2f (full exact), and M3 (recovery scan) on both unwiped and wiped images.

Usage:
    .venv/bin/python -m scripts.experiments.corpus_eval \\
        --corpus-dir study/corpora --out-dir study/corpus_eval
"""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import platform
import random
import re
import shutil
import sys
import time

from app.config.constants import (
    STANDARD_SINGLE_PASS_RANDOM,
    VERIFY_POLICY_CAPACITY_AWARE,
)
from app.core.audit.ledger import AuditLedger
from app.core.devices.enumerator import disk_image_info, get_backend
from app.core.devices.safety import assert_safe, classify_target
from app.core.erasure.drive_eraser import run_drive_erase
from app.core.erasure.keystream import current_algorithm
from app.core.erasure.fill_check import mark_wipe_fill_hits
from app.core.erasure.post_erase_verification import full_readback_confirmed, resolve_post_erase_verdict
from app.core.erasure.verifier import verify_pass
from app.core.recovery.bulk_extractor_engine import BulkExtractorEngine
from app.core.recovery.photorec_engine import photorec_binary
from app.core.recovery.scan_service import ScanSummary, run_recovery_scan
from app.utils.subprocess_utils import which_any
from scripts.experiments.compare_verification import (
    _format_size_label,
    _throughput_mb_s,
    _verdict_from_bool,
)
from scripts.experiments.photorec_random_fp import wilson_ci_95
from tests.fixtures.negative_controls import DEFAULT_BLOCK_SIZE, DEFAULT_WIPE_SEED

_HERMETIC_KEY = b"corpus-eval-hermetic-key-not-for-prod"
FILE_ENGINES = ("pytsk3", "photorec", "png_gap_carver")
PARTIAL_PREFIX_BYTES = 512
_TIER_RANK = {"unmatched": 0, "partial": 1, "complete+extra": 2, "exact": 3}

DFRWS_RAW_URL = "https://www.dropbox.com/s/genp058scvl8hbp/dfrws-2006-challenge.zip?dl=1"
DFRWS_FILES_URL = "https://www.dropbox.com/s/aqdsxy0juetbcym/dfrws-2006-challenge-files.zip?dl=1"
DFRWS_LAYOUT_URL = "https://github.com/dfrws/dfrws2006-challenge/blob/main/file-image-layout.md"
DFRWS_EXPECTED_RAW_MD5 = "bd09d612fc8b3f92662b98f9456f2ada"

NIST_BASE_URL = "https://cfreds-archive.nist.gov/FileCarving"
NIST_LAYOUT_URL = f"{NIST_BASE_URL}/ImageLayouts.htm"
NIST_TESTFILES_URL = f"{NIST_BASE_URL}/TestFiles/index.html"
NIST_LEVEL_DESCRIPTIONS = {
    "L0_Graphic": "Non-fragmented graphics files (6 files, contiguous)",
    "L1_Graphic": "Sequentially fragmented graphics files (6 files; 0-gap physically contiguous on disk)",
    "L2_Graphic": "Non-sequentially fragmented graphics files (6 files, out-of-order fragments)",
    "L3_Graphic": "Graphics files with missing fragments (6 files; incomplete on disk by construction)",
    "L4_Graphic": "Nested graphics files (7 files: 3 contiguous inner files, 4 fragmented outer files)",
    "L5_Graphic": "Braided graphics files (6 unique files; 02010025.pcx appears in two braids)",
}


@dataclass(frozen=True)
class GroundTruthFile:
    name: str
    file_type: str
    size_bytes: int
    sha256: str
    md5: str
    fragmented: bool
    data: bytes = field(repr=False)
    notes: str = ""


@dataclass(frozen=True)
class CorpusImageSpec:
    image_id: str
    corpus: str
    description: str
    image_path: Path
    url: str
    compressed_path: Path | None
    ground_truth_source: str
    ground_truth: list[GroundTruthFile]
    expected_md5: str | None = None
    layout_notes: str = ""


class _TableParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.tables: list[list[list[str]]] = []
        self._table: list[list[str]] | None = None
        self._row: list[str] | None = None
        self._cell: list[str] | None = None

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag == "table":
            self._table = []
        elif tag == "tr" and self._table is not None:
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._cell = []

    def handle_data(self, data: str) -> None:
        if self._cell is not None:
            self._cell.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag in ("td", "th") and self._cell is not None:
            self._row.append(" ".join("".join(self._cell).split()))
            self._cell = None
        elif tag == "tr" and self._row is not None:
            if any(self._row):
                self._table.append(self._row)
            self._row = None
        elif tag == "table" and self._table is not None:
            self.tables.append(self._table)
            self._table = None


def _file_hashes(path: Path) -> tuple[int, str, str]:
    sha = hashlib.sha256()
    md5 = hashlib.md5()
    size = 0
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            size += len(chunk)
            sha.update(chunk)
            md5.update(chunk)
    return size, sha.hexdigest(), md5.hexdigest()


def _mtime_iso(path: Path) -> str:
    ts = path.stat().st_mtime
    return datetime.fromtimestamp(ts, tz=timezone.utc).astimezone().isoformat(timespec="seconds")


def _common_prefix_len(a: bytes, b: bytes) -> int:
    limit = min(len(a), len(b))
    step = 65536
    pos = 0
    while pos + step <= limit and a[pos : pos + step] == b[pos : pos + step]:
        pos += step
    while pos < limit and a[pos] == b[pos]:
        pos += 1
    return pos


def match_candidate_to_ground_truth(
    cand_bytes: bytes,
    cand_sha256: str,
    gt_files: list[GroundTruthFile],
    *,
    prefix_len: int = PARTIAL_PREFIX_BYTES,
) -> tuple[GroundTruthFile | None, str, int]:
    """Match one recovered file against ground truth: exact > complete+extra > partial."""
    for gt in gt_files:
        if cand_sha256 == gt.sha256:
            return gt, "exact", gt.size_bytes

    for gt in gt_files:
        if len(cand_bytes) > gt.size_bytes and cand_bytes.startswith(gt.data):
            return gt, "complete+extra", gt.size_bytes

    best_gt: GroundTruthFile | None = None
    best_prefix = 0
    if len(cand_bytes) >= prefix_len:
        cand_head = cand_bytes[:prefix_len]
        for gt in gt_files:
            if gt.size_bytes >= prefix_len and gt.data[:prefix_len] == cand_head:
                plen = _common_prefix_len(cand_bytes, gt.data)
                if plen > best_prefix:
                    best_prefix = plen
                    best_gt = gt
    if best_gt is not None:
        return best_gt, "partial", best_prefix

    return None, "unmatched", 0


def _rate_with_ci(hits: int, total: int) -> dict:
    rate = (hits / total) if total > 0 else 0.0
    lo, hi = wilson_ci_95(hits, total)
    return {
        "hits": hits,
        "total": total,
        "rate": round(rate, 6),
        "rate_pct": round(rate * 100.0, 2),
        "wilson_ci_95": [round(lo, 6), round(hi, 6)],
        "wilson_ci_95_pct": [round(lo * 100.0, 2), round(hi * 100.0, 2)],
    }


def _summarize_gt_group(best_by_gt: dict[str, str], subset: list[GroundTruthFile]) -> dict:
    n = len(subset)
    exact = sum(1 for gt in subset if best_by_gt[gt.name] == "exact")
    complete_extra = sum(1 for gt in subset if best_by_gt[gt.name] == "complete+extra")
    partial = sum(1 for gt in subset if best_by_gt[gt.name] == "partial")
    missed = n - (exact + complete_extra + partial)
    return {
        "ground_truth_count": n,
        "exact": exact,
        "complete_extra": complete_extra,
        "partial": partial,
        "missed": missed,
        "recall_exact": _rate_with_ci(exact, n),
        "recall_exact_or_complete": _rate_with_ci(exact + complete_extra, n),
        "recall_any_prefix": _rate_with_ci(exact + complete_extra + partial, n),
    }


def _evaluate_recovery(
    summary: ScanSummary,
    engine_timings_s: dict[str, float],
    gt_files: list[GroundTruthFile],
) -> dict:
    """Evaluate file-recovery engines (and their union) against ground truth."""
    matched_records: list[dict] = []
    unmatched_by_engine: dict[str, list[dict]] = {e: [] for e in FILE_ENGINES}

    for cand in summary.file_candidates:
        cand_bytes = Path(cand.recovered_path).read_bytes()
        cand_sha = cand.sha256 or hashlib.sha256(cand_bytes).hexdigest()
        gt, tier, matched_prefix = match_candidate_to_ground_truth(cand_bytes, cand_sha, gt_files)
        ext = Path(cand.suggested_name).suffix.lower().lstrip(".") or "unknown"
        if gt is not None:
            matched_records.append({
                "engine": cand.source_engine,
                "suggested_name": cand.suggested_name,
                "candidate_size_bytes": len(cand_bytes),
                "candidate_sha256": cand_sha,
                "gt_name": gt.name,
                "gt_type": gt.file_type,
                "gt_fragmented": gt.fragmented,
                "tier": tier,
                "matched_prefix_bytes": matched_prefix,
            })
        else:
            unmatched_by_engine.setdefault(cand.source_engine, []).append({
                "engine": cand.source_engine,
                "suggested_name": cand.suggested_name,
                "file_type": cand.file_type,
                "extension": ext,
                "size_bytes": len(cand_bytes),
            })

    def _summarize_scope(records: list[dict], unmatched_list: list[dict]) -> dict:
        best_by_gt: dict[str, str] = {gt.name: "unmatched" for gt in gt_files}
        for rec in records:
            gname = rec["gt_name"]
            if _TIER_RANK[rec["tier"]] > _TIER_RANK[best_by_gt[gname]]:
                best_by_gt[gname] = rec["tier"]

        by_type: dict[str, dict] = {}
        for ftype in sorted({gt.file_type for gt in gt_files}):
            by_type[ftype] = _summarize_gt_group(
                best_by_gt, [gt for gt in gt_files if gt.file_type == ftype]
            )

        type_counts = Counter(u["file_type"] for u in unmatched_list)
        ext_counts = Counter(u["extension"] for u in unmatched_list)
        return {
            "overall": _summarize_gt_group(best_by_gt, gt_files),
            "contiguous": _summarize_gt_group(best_by_gt, [g for g in gt_files if not g.fragmented]),
            "fragmented": _summarize_gt_group(best_by_gt, [g for g in gt_files if g.fragmented]),
            "by_file_type": by_type,
            "per_gt_best_tier": best_by_gt,
            "unmatched_count": len(unmatched_list),
            "unmatched_by_file_type": dict(type_counts.most_common()),
            "unmatched_by_extension": dict(ext_counts.most_common()),
        }

    per_engine_eval = {
        eng: _summarize_scope(
            [r for r in matched_records if r["engine"] == eng],
            unmatched_by_engine.get(eng, []),
        )
        for eng in FILE_ENGINES
    }
    union_unmatched = [u for eng in FILE_ENGINES for u in unmatched_by_engine.get(eng, [])]
    union_eval = _summarize_scope(matched_records, union_unmatched)

    bulk_candidates = [c for c in summary.candidates if c.source_engine == BulkExtractorEngine.name]
    engine_runs = [
        {
            "name": r.name,
            "status": r.status,
            "candidates_found": r.candidates_found,
            "runtime_s": round(engine_timings_s.get(r.name, 0.0), 4),
            "error": r.error,
        }
        for r in summary.engine_runs
    ]

    return {
        "erase_verdict": summary.erase_verdict,
        "check_performed": summary.check_performed,
        "file_check_performed": summary.file_check_performed,
        "engine_runs": engine_runs,
        "per_engine": per_engine_eval,
        "union": union_eval,
        "matched_candidates": matched_records,
        "bulk_extractor_logged_only": [
            {"suggested_name": c.suggested_name, "size_bytes": c.size_bytes}
            for c in bulk_candidates
        ],
    }


def _run_recovery_timed(source_path: Path, scan_dir: Path, ledger: AuditLedger, label: str):
    """Run `run_recovery_scan` once with default engines, timing each engine via progress_cb."""
    if scan_dir.exists():
        shutil.rmtree(scan_dir, ignore_errors=True)
    scan_dir.mkdir(parents=True, exist_ok=True)

    engine_timings_s: dict[str, float] = {}
    active_engine: str | None = None
    phase_t0 = time.perf_counter()

    def _progress(msg: str) -> None:
        nonlocal active_engine, phase_t0
        now = time.perf_counter()
        if active_engine is not None:
            engine_timings_s[active_engine] = now - phase_t0
        m = re.match(r"^scanning with (\S+)\.\.\.$", msg)
        active_engine = m.group(1) if m else None
        phase_t0 = now

    t0 = time.perf_counter()
    summary = run_recovery_scan(
        source_path=str(source_path),
        output_dir=str(scan_dir),
        ledger=ledger,
        progress_cb=_progress,
        target_label=label,
    )
    total_s = time.perf_counter() - t0
    return summary, engine_timings_s, total_s


def _run_m1_m2_checks(image_path: Path, size_bytes: int, wipe_seed: bytes, keystream_algo: str) -> dict:
    """Run M1 (entropy sampled), M2s (exact sampled), and M2f (exact full) at 4 KiB blocks."""
    out: dict[str, dict] = {}
    specs = (
        ("method1_sampled_entropy", None, None, VERIFY_POLICY_CAPACITY_AWARE, None),
        ("method2_exact_sampled", wipe_seed, keystream_algo, VERIFY_POLICY_CAPACITY_AWARE, None),
        ("method2_exact_full", wipe_seed, keystream_algo, None, 1.0),
    )
    with open(image_path, "rb") as f:
        for key, seed, algo, policy, frac in specs:
            t0 = time.perf_counter()
            res = verify_pass(
                f,
                size_bytes,
                "random",
                block_size=DEFAULT_BLOCK_SIZE,
                seed=seed,
                expected_algorithm=algo,
                rng=random.Random(0) if frac is None else None,
                verify_fraction=frac,
                sampling_policy=policy,
            )
            elapsed_s = time.perf_counter() - t0
            elapsed_ms = elapsed_s * 1000.0
            bytes_read = sum(min(DEFAULT_BLOCK_SIZE, size_bytes - off) for off in res.offsets_checked)
            out[key] = {
                "verdict": _verdict_from_bool(res.ok),
                "ok": res.ok,
                "time_s": round(elapsed_s, 6),
                "time_ms": round(elapsed_ms, 2),
                "bytes_read": bytes_read,
                "throughput_mb_s": _throughput_mb_s(bytes_read, elapsed_ms),
                "samples_checked": res.samples_checked,
                "total_blocks": res.total_blocks,
                "sampled_fraction": res.sampled_fraction,
                "failures": len(res.failures),
                "coverage_upper_bound": res.coverage_upper_bound,
            }
    return out


def _m3_summary_dict(summary: ScanSummary, engine_timings_s: dict[str, float], total_s: float, size_bytes: int, post_erase_verdict: str | None = None) -> dict:
    elapsed_ms = total_s * 1000.0
    m3_verdict = summary.erase_verdict.upper().replace("DATA_FOUND", "DIRTY")
    m3_incl_be = (
        "NOT_PERFORMED"
        if not summary.check_performed
        else ("DIRTY" if summary.candidates else "CLEAN")
    )
    out = {
        "verdict": m3_verdict,
        "erase_verdict": summary.erase_verdict,
        "verdict_including_bulk_extractor": m3_incl_be,
        "time_s": round(total_s, 6),
        "time_ms": round(elapsed_ms, 2),
        "throughput_mb_s": _throughput_mb_s(size_bytes, elapsed_ms),
        "total_candidates": len(summary.candidates),
        "file_candidates": len(summary.file_candidates),
        "per_engine": {
            r.name: {
                "status": r.status,
                "candidates_found": r.candidates_found,
                "runtime_s": round(engine_timings_s.get(r.name, 0.0), 4),
                "error": r.error,
            }
            for r in summary.engine_runs
        },
        "file_candidate_details": [
            {
                "source_engine": c.source_engine,
                "suggested_name": c.suggested_name,
                "file_type": c.file_type,
                "size_bytes": c.size_bytes,
                "source_offset": c.source_offset,
                "sha256": c.sha256,
            }
            for c in summary.file_candidates
        ],
    }
    if post_erase_verdict is not None:
        out["post_erase_verdict"] = post_erase_verdict.upper().replace("DATA_FOUND", "DIRTY")
        out["post_erase_verdict_raw"] = post_erase_verdict
    return out


def _evaluate_wipe_check(
    spec: CorpusImageSpec,
    size_bytes: int,
    unwiped_summary: ScanSummary,
    unwiped_timings_s: dict[str, float],
    unwiped_total_s: float,
    work_dir: Path,
    ledger: AuditLedger,
    *,
    keep_wiped_images: bool = False,
) -> dict:
    """Run M1/M2s/M2f/M3 on unwiped original and on an AES-CTR wiped copy."""
    algo = current_algorithm()
    unwiped_checks = _run_m1_m2_checks(spec.image_path, size_bytes, DEFAULT_WIPE_SEED, algo)
    unwiped_checks["method3_recovery_scan"] = _m3_summary_dict(
        unwiped_summary, unwiped_timings_s, unwiped_total_s, size_bytes
    )

    wiped_dir = work_dir / "wiped_images"
    wiped_dir.mkdir(parents=True, exist_ok=True)
    wiped_path = wiped_dir / f"{spec.image_id}_wiped.img"
    shutil.copyfile(spec.image_path, wiped_path)

    backend = get_backend()
    try:
        info = disk_image_info(str(wiped_path))
        safety = classify_target(info, backend)
        assert info.is_disk_image and safety.allowed, f"Safety check failed for {wiped_path}: {safety}"
        assert_safe(info, backend)

        t0 = time.perf_counter()
        erase_res = run_drive_erase(
            info,
            backend,
            STANDARD_SINGLE_PASS_RANDOM,
            ledger,
            simulation_mode=False,
            user_confirmed=True,
            verify_fraction=1.0,
            random_seed=DEFAULT_WIPE_SEED,
        )
        wipe_s = time.perf_counter() - t0
        if not erase_res.ok:
            raise RuntimeError(f"Wipe failed on {wiped_path}: {erase_res.error}")

        used_algo = erase_res.pass_results[0].keystream_algorithm or algo
        wiped_checks = _run_m1_m2_checks(wiped_path, size_bytes, DEFAULT_WIPE_SEED, used_algo)
        wiped_summary, wiped_timings_s, wiped_scan_s = _run_recovery_timed(
            wiped_path,
            work_dir / "scans_wiped" / spec.image_id,
            ledger,
            f"{spec.image_id} [wiped]",
        )
        mark_wipe_fill_hits(
            wiped_summary.candidates, str(wiped_path), erase_res, size_bytes,
            every_byte_matched=full_readback_confirmed(erase_res),
        )
        post_verdict = resolve_post_erase_verdict(wiped_summary, erase_res)
        wiped_checks["method3_recovery_scan"] = _m3_summary_dict(
            wiped_summary,
            wiped_timings_s,
            wiped_scan_s,
            size_bytes,
            post_erase_verdict=post_verdict,
        )
        return {
            "safety_verdict": {"allowed": safety.allowed, "reason": safety.reason},
            "wipe": {
                "standard": STANDARD_SINGLE_PASS_RANDOM,
                "seed_hex": DEFAULT_WIPE_SEED.hex(),
                "keystream_algorithm": used_algo,
                "ok": erase_res.ok,
                "duration_s": round(wipe_s, 4),
            },
            "unwiped": unwiped_checks,
            "wiped": wiped_checks,
        }
    finally:
        if not keep_wiped_images:
            wiped_path.unlink(missing_ok=True)


def _load_dfrws_spec(corpus_dir: Path) -> CorpusImageSpec:
    dfrws_dir = corpus_dir / "dfrws2006"
    raw_path = dfrws_dir / "dfrws-2006-challenge.raw"
    fullfiles_dir = dfrws_dir / "fullfiles"
    if not raw_path.is_file() or not fullfiles_dir.is_dir():
        raise FileNotFoundError(f"Missing DFRWS 2006 image or fullfiles under {dfrws_dir}")

    raw_bytes = raw_path.read_bytes()
    actual_md5 = hashlib.md5(raw_bytes).hexdigest()
    if actual_md5 != DFRWS_EXPECTED_RAW_MD5:
        raise ValueError(f"DFRWS 2006 MD5 mismatch: got {actual_md5}, expected {DFRWS_EXPECTED_RAW_MD5}")

    gt_files: list[GroundTruthFile] = []
    for p in sorted(fullfiles_dir.iterdir()):
        if not p.is_file():
            continue
        data = p.read_bytes()
        is_contig = raw_bytes.find(data) != -1
        gt_files.append(
            GroundTruthFile(
                name=p.name,
                file_type=p.suffix.lower().lstrip("."),
                size_bytes=len(data),
                sha256=hashlib.sha256(data).hexdigest(),
                md5=hashlib.md5(data).hexdigest(),
                fragmented=not is_contig,
                data=data,
            )
        )

    zip_path = dfrws_dir / "dfrws-2006-challenge.zip"
    return CorpusImageSpec(
        image_id="dfrws2006",
        corpus="DFRWS 2006",
        description="DFRWS 2006 File Carving Challenge raw image (32 files across 22 scenarios; no filesystem)",
        image_path=raw_path,
        url=DFRWS_RAW_URL,
        compressed_path=zip_path if zip_path.is_file() else None,
        ground_truth_source=f"{DFRWS_FILES_URL} + {DFRWS_LAYOUT_URL}",
        ground_truth=gt_files,
        expected_md5=DFRWS_EXPECTED_RAW_MD5,
        layout_notes="15 contiguous, 17 fragmented per file-image-layout.md and byte-offset check",
    )


def _parse_nist_graphic_layouts(layout_html: Path) -> dict[str, list[str]]:
    """Parse L0_Graphic..L5_Graphic unique ground-truth filenames from ImageLayouts.htm."""
    parser = _TableParser()
    parser.feed(layout_html.read_text(encoding="utf-8", errors="replace"))
    out: dict[str, list[str]] = {}
    for table in parser.tables:
        if not table or len(table[0]) != 1:
            continue
        header = table[0][0]
        m = re.match(r"^(L\d+_Graphic)\.dd drive layout$", header)
        if not m:
            continue
        level_id = m.group(1)
        seen: list[str] = []
        for row in table[1:]:
            if not row or row[0] in ("File", "Fill"):
                continue
            name = re.sub(r"\s*\([^)]*\)\s*$", "", row[0]).strip()
            if name == "000_021.png":  # NIST HTML table typo in L1_Graphic
                name = "000_0021.png"
            if name not in seen:
                seen.append(name)
        out[level_id] = seen
    return out


def _load_nist_specs(corpus_dir: Path) -> list[CorpusImageSpec]:
    nist_dir = corpus_dir / "nist_cfreds"
    orig_dir = nist_dir / "original_files"
    layout_html = nist_dir / "ImageLayouts.htm"
    if not orig_dir.is_dir() or not layout_html.is_file():
        raise FileNotFoundError(f"Missing NIST CFReDS files under {nist_dir}")

    layouts = _parse_nist_graphic_layouts(layout_html)
    orig_cache: dict[str, bytes] = {
        p.name: p.read_bytes() for p in sorted(orig_dir.iterdir()) if p.is_file()
    }

    specs: list[CorpusImageSpec] = []
    for lvl in range(6):
        level_id = f"L{lvl}_Graphic"
        dd_path = nist_dir / f"{level_id}.dd"
        if not dd_path.is_file():
            continue
        dd_bytes = dd_path.read_bytes()
        bz2_path = nist_dir / f"{level_id}.dd.bz2"
        names = layouts[level_id]
        gt_files: list[GroundTruthFile] = []
        for name in names:
            data = orig_cache[name]
            is_contig = dd_bytes.find(data) != -1
            note = ""
            if level_id == "L1_Graphic":
                note = "NIST Level 1 (sequentially fragmented, 0-gap contiguous on disk)"
            elif level_id == "L3_Graphic":
                note = "NIST Level 3 (missing fragments on disk by construction)"
            elif level_id == "L5_Graphic" and name == "02010025.pcx":
                note = "Appears in two separate braids in L5_Graphic.dd"
            gt_files.append(
                GroundTruthFile(
                    name=name,
                    file_type=Path(name).suffix.lower().lstrip("."),
                    size_bytes=len(data),
                    sha256=hashlib.sha256(data).hexdigest(),
                    md5=hashlib.md5(data).hexdigest(),
                    fragmented=not is_contig,
                    data=data,
                    notes=note,
                )
            )
        specs.append(
            CorpusImageSpec(
                image_id=level_id,
                corpus="NIST CFReDS",
                description=NIST_LEVEL_DESCRIPTIONS[level_id],
                image_path=dd_path,
                url=f"{NIST_BASE_URL}/Images/{level_id}.dd.bz2",
                compressed_path=bz2_path if bz2_path.is_file() else None,
                ground_truth_source=f"{NIST_TESTFILES_URL} + {NIST_LAYOUT_URL}",
                ground_truth=gt_files,
                layout_notes=NIST_LEVEL_DESCRIPTIONS[level_id],
            )
        )
    return specs


def _image_provenance(spec: CorpusImageSpec) -> dict:
    img_size, img_sha, img_md5 = _file_hashes(spec.image_path)
    comp_info = None
    if spec.compressed_path is not None:
        c_size, c_sha, c_md5 = _file_hashes(spec.compressed_path)
        comp_info = {
            "filename": spec.compressed_path.name,
            "size_bytes": c_size,
            "sha256": c_sha,
            "md5": c_md5,
            "downloaded_at": _mtime_iso(spec.compressed_path),
        }
    return {
        "image_id": spec.image_id,
        "corpus": spec.corpus,
        "description": spec.description,
        "url": spec.url,
        "download_date": _mtime_iso(spec.compressed_path or spec.image_path),
        "compressed": comp_info,
        "image_filename": spec.image_path.name,
        "size_bytes": img_size,
        "size_label": _format_size_label(img_size),
        "sha256": img_sha,
        "md5": img_md5,
        "expected_md5": spec.expected_md5,
        "ground_truth_source": spec.ground_truth_source,
        "ground_truth_count": len(spec.ground_truth),
        "contiguous_count": sum(1 for g in spec.ground_truth if not g.fragmented),
        "fragmented_count": sum(1 for g in spec.ground_truth if g.fragmented),
        "layout_notes": spec.layout_notes,
        "ground_truth_files": [
            {
                "name": g.name,
                "file_type": g.file_type,
                "size_bytes": g.size_bytes,
                "sha256": g.sha256,
                "md5": g.md5,
                "fragmented": g.fragmented,
                "notes": g.notes,
            }
            for g in spec.ground_truth
        ],
    }


def _fmt_recall(cell: dict) -> str:
    re_ = cell["recall_exact"]
    rec_ = cell["recall_exact_or_complete"]
    ci_e = re_["wilson_ci_95_pct"]
    ci_c = rec_["wilson_ci_95_pct"]
    if re_["hits"] == rec_["hits"]:
        return f"{re_['hits']}/{re_['total']} ({re_['rate_pct']:.1f}%, CI {ci_e[0]:.1f}–{ci_e[1]:.1f}%)"
    return (
        f"exact {re_['hits']}/{re_['total']} ({re_['rate_pct']:.1f}%, CI {ci_e[0]:.1f}–{ci_e[1]:.1f}%); "
        f"exact+extra {rec_['hits']}/{rec_['total']} ({rec_['rate_pct']:.1f}%, CI {ci_c[0]:.1f}–{ci_c[1]:.1f}%)"
    )


def format_markdown(payload: dict) -> str:
    env = payload["environment"]
    lines: list[str] = [
        "# Forensic Corpus Evaluation Results",
        "",
        (
            f"Date: `{env['date']}` | Platform: `{env['platform']}` | Python: `{env['python_version']}` | "
            f"Keystream: `{env['keystream_algorithm']}` | Wipe seed: `{env['wipe_seed_hex']}` | "
            f"Wall time: `{env['total_wall_time_s']:.2f} s`"
        ),
        "",
        f"Tools: PhotoRec `{env['photorec_binary']}`, bulk_extractor `{env['bulk_extractor_binary']}`",
        "",
        "## 1. Corpus Provenance",
        "",
        "| Image | Corpus | Size (bytes) | Image SHA-256 | URL | GT (Contig / Frag) | Download Date |",
        "|---|---|---:|---|---|---:|---|",
    ]
    for item in payload["images"]:
        p = item["provenance"]
        lines.append(
            f"| `{p['image_id']}` | {p['corpus']} | {p['size_bytes']:,} | `{p['sha256'][:16]}...` "
            f"| {p['url']} | {p['ground_truth_count']} ({p['contiguous_count']} / {p['fragmented_count']}) "
            f"| `{p['download_date']}` |"
        )

    lines.extend([
        "",
        "## 2. Positive Control: Recovery Recall by Image & Engine",
        "",
        "| Image | Scope | Exact | Complete+Extra | Partial (>=512B) | Exact Recall (95% CI) | Exact+Complete Recall (95% CI) | Unmatched | Verdict / Runtime |",
        "|---|---|---:|---:|---:|---|---|---:|---|",
    ])
    for item in payload["images"]:
        img_id = item["provenance"]["image_id"]
        rec = item["recovery"]
        verdict = rec["erase_verdict"]
        run_map = {r["name"]: r for r in rec["engine_runs"]}
        for scope_key, label in (
            ("pytsk3", "pytsk3"),
            ("photorec", "photorec"),
            ("png_gap_carver", "png_gap_carver"),
            ("union", "union (3 engines)"),
        ):
            sc = rec["per_engine"][scope_key] if scope_key != "union" else rec["union"]
            ov = sc["overall"]
            re_ = ov["recall_exact"]
            rc_ = ov["recall_exact_or_complete"]
            rt_str = (
                f"{verdict} ({run_map[scope_key]['status']}, {run_map[scope_key]['runtime_s']:.2f}s)"
                if scope_key in run_map
                else f"{verdict} ({item['recovery_total_s']:.2f}s total)"
            )
            lines.append(
                f"| `{img_id}` | {label} | {ov['exact']} | {ov['complete_extra']} | {ov['partial']} "
                f"| {re_['hits']}/{re_['total']} ({re_['rate_pct']:.1f}%, {re_['wilson_ci_95_pct'][0]:.1f}–{re_['wilson_ci_95_pct'][1]:.1f}%) "
                f"| {rc_['hits']}/{rc_['total']} ({rc_['rate_pct']:.1f}%, {rc_['wilson_ci_95_pct'][0]:.1f}–{rc_['wilson_ci_95_pct'][1]:.1f}%) "
                f"| {sc['unmatched_count']} | {rt_str} |"
            )

    lines.extend([
        "",
        "## 3. Contiguous vs Fragmented Ground-Truth Split",
        "",
        "| Image | Engine | Contiguous (Exact / +Extra / Partial) | Fragmented (Exact / +Extra / Partial) |",
        "|---|---|---|---|",
    ])
    for item in payload["images"]:
        img_id = item["provenance"]["image_id"]
        rec = item["recovery"]
        for scope_key, label in (("photorec", "photorec"), ("png_gap_carver", "png_gap_carver"), ("union", "union")):
            sc = rec["per_engine"][scope_key] if scope_key != "union" else rec["union"]
            cg = sc["contiguous"]
            fg = sc["fragmented"]
            cg_s = f"{_fmt_recall(cg)} [partial={cg['partial']}]" if cg["ground_truth_count"] else "n/a (0)"
            fg_s = f"{_fmt_recall(fg)} [partial={fg['partial']}]" if fg["ground_truth_count"] else "n/a (0)"
            lines.append(f"| `{img_id}` | {label} | {cg_s} | {fg_s} |")

    lines.extend([
        "",
        "## 4. Per-Category (File Type) Recall (Union of File Engines)",
        "",
        "| Image | Type | Count | Exact | Complete+Extra | Partial | Exact+Complete Recall (95% CI) |",
        "|---|---|---:|---:|---:|---:|---|",
    ])
    for item in payload["images"]:
        img_id = item["provenance"]["image_id"]
        by_type = item["recovery"]["union"]["by_file_type"]
        for ftype, st in by_type.items():
            rc = st["recall_exact_or_complete"]
            lines.append(
                f"| `{img_id}` | `{ftype}` | {st['ground_truth_count']} | {st['exact']} | {st['complete_extra']} "
                f"| {st['partial']} | {rc['hits']}/{rc['total']} ({rc['rate_pct']:.1f}%, {rc['wilson_ci_95_pct'][0]:.1f}–{rc['wilson_ci_95_pct'][1]:.1f}%) |"
            )

    lines.extend([
        "",
        "## 5. Negative Control: Wipe & Four-Path Verification",
        "",
        "| Image | State | M1 Entropy | M2 Sampled Exact | M2 Full Exact | M3 Recovery (Post-Erase Verdict) |",
        "|---|---|---|---|---|---|",
    ])
    for item in payload["images"]:
        img_id = item["provenance"]["image_id"]
        wc = item["wipe_check"]
        for state in ("unwiped", "wiped"):
            st = wc[state]
            m1, m2s, m2f, m3 = (
                st["method1_sampled_entropy"],
                st["method2_exact_sampled"],
                st["method2_exact_full"],
                st["method3_recovery_scan"],
            )
            m3_lbl = m3["post_erase_verdict"] if state == "wiped" else m3["verdict"]
            if state == "wiped" and m3["post_erase_verdict"] != m3["verdict"]:
                m3_lbl = f"{m3['post_erase_verdict']} (scan={m3['verdict']})"
            lines.append(
                f"| `{img_id}` | {state} "
                f"| {m1['verdict']} ({m1['time_ms']:.1f} ms) "
                f"| {m2s['verdict']} ({m2s['time_ms']:.1f} ms) "
                f"| {m2f['verdict']} ({m2f['time_ms']:.1f} ms) "
                f"| {m3_lbl} ({m3['file_candidates']} file, {m3['total_candidates']} total, {m3['time_s']:.2f}s) |"
            )

    lines.append("")
    return "\n".join(lines)


def run_evaluation(
    corpus_dir: Path,
    out_dir: Path,
    *,
    keep_wiped_images: bool = False,
) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    t_start = time.perf_counter()
    run_date = datetime.now().astimezone().isoformat(timespec="seconds")

    specs = [_load_dfrws_spec(corpus_dir), *_load_nist_specs(corpus_dir)]
    audit_path = out_dir / "audit.sqlite3"
    audit_path.unlink(missing_ok=True)
    ledger = AuditLedger(audit_path, hmac_key=_HERMETIC_KEY)

    image_results: list[dict] = []
    try:
        for spec in specs:
            print(f"[corpus_eval] Evaluating {spec.image_id} ({spec.image_path.name})...", flush=True)
            prov = _image_provenance(spec)
            unwiped_summary, unwiped_timings_s, unwiped_total_s = _run_recovery_timed(
                spec.image_path,
                out_dir / "scans_unwiped" / spec.image_id,
                ledger,
                f"{spec.image_id} [unwiped]",
            )
            recovery_eval = _evaluate_recovery(unwiped_summary, unwiped_timings_s, spec.ground_truth)
            wipe_eval = _evaluate_wipe_check(
                spec,
                prov["size_bytes"],
                unwiped_summary,
                unwiped_timings_s,
                unwiped_total_s,
                out_dir,
                ledger,
                keep_wiped_images=keep_wiped_images,
            )
            image_results.append({
                "provenance": prov,
                "recovery_total_s": round(unwiped_total_s, 4),
                "recovery": recovery_eval,
                "wipe_check": wipe_eval,
            })
    finally:
        ledger.close()

    total_wall_s = round(time.perf_counter() - t_start, 4)
    payload = {
        "environment": {
            "date": run_date,
            "platform": platform.platform(),
            "machine": platform.machine(),
            "python_version": platform.python_version(),
            "block_size_bytes": DEFAULT_BLOCK_SIZE,
            "keystream_algorithm": current_algorithm(),
            "wipe_seed_hex": DEFAULT_WIPE_SEED.hex(),
            "sampling_policy": VERIFY_POLICY_CAPACITY_AWARE,
            "photorec_binary": photorec_binary(),
            "bulk_extractor_binary": which_any("bulk_extractor", "bulk_extractor64"),
            "total_wall_time_s": total_wall_s,
        },
        "images": image_results,
    }
    (out_dir / "results.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    md = format_markdown(payload)
    (out_dir / "results.md").write_text(md + "\n", encoding="utf-8")
    return payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate VERA recovery and wipe verification on standard corpora.")
    parser.add_argument("--corpus-dir", type=Path, default=Path("study/corpora"))
    parser.add_argument("--out-dir", type=Path, default=Path("study/corpus_eval"))
    parser.add_argument("--keep-wiped-images", action="store_true")
    args = parser.parse_args(argv)

    run_evaluation(args.corpus_dir, args.out_dir, keep_wiped_images=args.keep_wiped_images)
    print(f"Results written to: {args.out_dir / 'results.json'} and {args.out_dir / 'results.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
