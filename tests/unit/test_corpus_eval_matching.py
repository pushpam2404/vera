"""Unit tests for the ground-truth matching logic in scripts/experiments/corpus_eval.py."""
from __future__ import annotations

import hashlib
from pathlib import Path

from app.core.recovery.engine_base import RecoveredFileCandidate
from app.core.recovery.scan_service import EngineRun, ScanSummary
from scripts.experiments.corpus_eval import (
    GroundTruthFile,
    _evaluate_recovery,
    match_candidate_to_ground_truth,
)


def _gt(name: str, data: bytes, *, fragmented: bool = False) -> GroundTruthFile:
    return GroundTruthFile(
        name=name,
        file_type=Path(name).suffix.lower().lstrip("."),
        size_bytes=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        md5=hashlib.md5(data).hexdigest(),
        fragmented=fragmented,
        data=data,
    )


def test_match_tiers_exact_complete_extra_partial_and_unmatched():
    gt_a = _gt("a.jpg", b"A" * 1024, fragmented=False)
    gt_b = _gt("b.png", b"B" * 2048, fragmented=True)
    gts = [gt_a, gt_b]

    # Exact match
    m_gt, tier, plen = match_candidate_to_ground_truth(gt_a.data, gt_a.sha256, gts)
    assert m_gt == gt_a
    assert tier == "exact"
    assert plen == 1024

    # Complete + trailing padding
    padded = gt_a.data + b"\x00" * 128
    m_gt, tier, plen = match_candidate_to_ground_truth(
        padded, hashlib.sha256(padded).hexdigest(), gts
    )
    assert m_gt == gt_a
    assert tier == "complete+extra"
    assert plen == 1024

    # Partial (>= 512 byte prefix)
    partial = gt_b.data[:700] + b"X" * 500
    m_gt, tier, plen = match_candidate_to_ground_truth(
        partial, hashlib.sha256(partial).hexdigest(), gts
    )
    assert m_gt == gt_b
    assert tier == "partial"
    assert plen == 700

    # Short prefix (< 512 bytes) does NOT qualify as partial
    short = gt_b.data[:511]
    m_gt, tier, plen = match_candidate_to_ground_truth(
        short, hashlib.sha256(short).hexdigest(), gts
    )
    assert m_gt is None
    assert tier == "unmatched"
    assert plen == 0


def test_evaluate_recovery_union_best_tier_and_unmatched(tmp_path: Path):
    gt_contig = _gt("contig.jpg", b"C" * 1024, fragmented=False)
    gt_frag = _gt("frag.png", b"P" * 2048, fragmented=True)

    p_partial = tmp_path / "f1.png"
    p_partial.write_bytes(gt_frag.data[:512] + b"Z" * 256)
    p_exact = tmp_path / "f2.png"
    p_exact.write_bytes(gt_frag.data)
    p_extra = tmp_path / "f3.jpg"
    p_extra.write_bytes(gt_contig.data + b"\x00" * 64)
    p_bogus = tmp_path / "bogus.swf"
    p_bogus.write_bytes(b"FWS" + b"\x00" * 600)
    p_be = tmp_path / "email.txt"
    p_be.write_bytes(b"a@example.com\n")

    summary = ScanSummary(
        source_path="dummy.img",
        candidates=[
            RecoveredFileCandidate("photorec", str(p_partial), "f1.png", p_partial.stat().st_size, file_type="PNG"),
            RecoveredFileCandidate("photorec", str(p_extra), "f3.jpg", p_extra.stat().st_size, file_type="JPEG"),
            RecoveredFileCandidate("photorec", str(p_bogus), "bogus.swf", p_bogus.stat().st_size, file_type="unknown"),
            RecoveredFileCandidate("png_gap_carver", str(p_exact), "f2.png", p_exact.stat().st_size, file_type="PNG"),
            RecoveredFileCandidate("bulk_extractor", str(p_be), "email.txt", p_be.stat().st_size, file_type="txt"),
        ],
        engines_used=["pytsk3", "photorec", "png_gap_carver", "bulk_extractor"],
        engines_unavailable=[],
        engine_runs=[
            EngineRun("pytsk3", "ran", 0),
            EngineRun("photorec", "ran", 3),
            EngineRun("png_gap_carver", "ran", 1),
            EngineRun("bulk_extractor", "ran", 1),
        ],
    )

    res = _evaluate_recovery(
        summary,
        {"pytsk3": 0.01, "photorec": 0.5, "png_gap_carver": 0.2, "bulk_extractor": 0.3},
        [gt_contig, gt_frag],
    )

    pr = res["per_engine"]["photorec"]
    assert pr["overall"]["exact"] == 0
    assert pr["overall"]["complete_extra"] == 1
    assert pr["overall"]["partial"] == 1
    assert pr["unmatched_count"] == 1
    assert pr["unmatched_by_extension"] == {"swf": 1}

    pgc = res["per_engine"]["png_gap_carver"]
    assert pgc["fragmented"]["exact"] == 1
    assert pgc["contiguous"]["exact"] == 0
    assert pgc["unmatched_count"] == 0

    union = res["union"]
    assert union["overall"]["exact"] == 1
    assert union["overall"]["complete_extra"] == 1
    assert union["overall"]["partial"] == 0
    assert union["overall"]["recall_exact_or_complete"]["hits"] == 2
    assert union["overall"]["recall_exact_or_complete"]["total"] == 2
    assert union["unmatched_count"] == 1
    assert len(res["bulk_extractor_logged_only"]) == 1
