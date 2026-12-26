"""Recovery orchestration: run engines -> hash + classify + score each
candidate -> cross-engine agreement -> audit log.

Cross-engine agreement is detected by comparing SHA-256 hashes of
recovered bytes across engines — if pytsk3 and PhotoRec each
independently recovered the same content, that's a strong signal the
recovery is genuine, regardless of what each engine named the file.
"""
from __future__ import annotations

import hashlib
import os
import threading
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Callable

try:
    import ppdeep
    _PPDEEP_AVAILABLE = True
except ImportError:
    _PPDEEP_AVAILABLE = False

from app.config.constants import ACTION_RECOVERY_SCAN
from app.core.audit.ledger import AuditLedger
from app.core.erasure.verifier import VerificationResult
from app.core.recovery.classifier import classify
from app.core.recovery.confidence import score_candidate
from app.core.recovery.engine_base import RecoveredFileCandidate, RecoveryEngine
from app.core.recovery.photorec_engine import PhotoRecEngine
from app.core.recovery.png_gap_engine import PngGapEngine
from app.core.recovery.tsk_engine import TskEngine
from app.core.recovery.bulk_extractor_engine import BulkExtractorEngine
from app.utils.logging_setup import get_logger

logger = get_logger(__name__)

ProgressCallback = Callable[[str], None]  # (status message)

_FUZZY_HASH_MAX_BYTES = 4 * 1024 * 1024


_WIPE_FILL = ("match", "covered")


@dataclass
class EngineRun:
    name: str
    status: str  # "ran" | "crashed" | "unavailable" | "skipped"
    candidates_found: int
    error: str | None = None


@dataclass
class ScanSummary:
    source_path: str
    candidates: list[RecoveredFileCandidate]
    engines_used: list[str]
    engines_unavailable: list[str]
    engine_runs: list[EngineRun] = field(default_factory=list)
    copy_check: VerificationResult | None = None  # full comparison of the scanned local copy with the fill

    @property
    def check_performed(self) -> bool:
        """True only if at least one engine completed without crashing.
        Zero candidates from zero working engines is NOT evidence of erasure."""
        return any(r.status == "ran" for r in self.engine_runs)

    # Erasure verdict rule. bulk_extractor's regex scanners match random bytes by
    # chance (measured: false email/domain hits on every random-filled image
    # >= 512 MiB), so it cannot tell a clean random-fill wipe from a dirty one.
    # Only file-recovery engines decide "clean" vs "data_found" vs "incomplete".
    _NON_VERDICT_ENGINES = frozenset({"bulk_extractor"})

    @property
    def file_check_performed(self) -> bool:
        return any(r.status == "ran" and r.name not in self._NON_VERDICT_ENGINES for r in self.engine_runs)

    @property
    def file_candidates(self) -> list[RecoveredFileCandidate]:
        return [
            c
            for c in self.candidates
            if c.source_engine not in self._NON_VERDICT_ENGINES and c.fill_check not in _WIPE_FILL
        ]

    @property
    def set_aside(self) -> list[RecoveredFileCandidate]:
        """Hits that are the wipe's own fill: still listed, never counted as found files."""
        return [c for c in self.candidates if c.fill_check in _WIPE_FILL]

    @property
    def engines_crashed(self) -> list[str]:
        return [r.name for r in self.engine_runs if r.status == "crashed"]

    @property
    def file_engines_crashed(self) -> list[str]:
        return [
            r.name
            for r in self.engine_runs
            if r.status == "crashed" and r.name not in self._NON_VERDICT_ENGINES
        ]

    @property
    def engines_skipped(self) -> list[str]:
        return [r.name for r in self.engine_runs if r.status == "skipped"]

    @property
    def file_engines_skipped(self) -> list[str]:
        return [
            r.name
            for r in self.engine_runs
            if r.status == "skipped" and r.name not in self._NON_VERDICT_ENGINES
        ]

    @property
    def file_engines_unavailable(self) -> list[str]:
        names = [
            r.name
            for r in self.engine_runs
            if r.status == "unavailable" and r.name not in self._NON_VERDICT_ENGINES
        ]
        for name in self.engines_unavailable:
            if name not in self._NON_VERDICT_ENGINES and name not in names:
                names.append(name)
        return names

    @property
    def erase_verdict(self) -> str:
        if not self.file_check_performed:
            return "not_performed"
        if self.file_candidates:
            return "data_found"
        if self.file_engines_crashed or self.file_engines_skipped or self.file_engines_unavailable:
            return "incomplete"
        return "clean"


def format_incomplete_engines_detail(unfinished: list[str], unavailable: list[str]) -> str:
    """Describe why a post-erase verification scan was incomplete."""
    parts: list[str] = []
    if unfinished:
        parts.append(f"{', '.join(unfinished)} did not finish")
    if unavailable:
        parts.append(f"{', '.join(unavailable)} not installed")
    return "; ".join(parts) or "one or more recovery engines did not run or finish"


def _default_engines() -> list[RecoveryEngine]:
    return [TskEngine(), PhotoRecEngine(), PngGapEngine(), BulkExtractorEngine()]


def _hash_file(path: str) -> tuple[str | None, str | None]:
    """Returns (sha256, fuzzy_hash)."""
    sha256_hash = None
    fuzzy_hash = None
    try:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                h.update(chunk)
        sha256_hash = h.hexdigest()
    except OSError:
        pass
        
    # ppdeep is pure Python (~minutes per 30 MB); larger files would stall the scan.
    if _PPDEEP_AVAILABLE:
        try:
            if os.path.getsize(path) <= _FUZZY_HASH_MAX_BYTES:
                fuzzy_hash = ppdeep.hash_from_file(path)
        except Exception as exc:
            logger.debug("ppdeep failed: %s", exc)
            
    return sha256_hash, fuzzy_hash


def run_recovery_scan(
    source_path: str,
    output_dir: str,
    ledger: AuditLedger,
    engines: list[RecoveryEngine] | None = None,
    progress_cb: ProgressCallback | None = None,
    target_label: str | None = None,
    cancel_event: threading.Event | None = None,
) -> ScanSummary:
    engines = engines if engines is not None else _default_engines()
    engines_used, engines_unavailable = [], []
    engine_runs: list[EngineRun] = []
    all_candidates: list[RecoveredFileCandidate] = []

    for engine in engines:
        if cancel_event is not None and cancel_event.is_set():
            engine_runs.append(EngineRun(engine.name, "skipped", 0))
            continue
        if not engine.is_available():
            engines_unavailable.append(engine.name)
            engine_runs.append(EngineRun(engine.name, "unavailable", 0))
            continue
        if progress_cb:
            progress_cb(f"scanning with {engine.name}...")
        try:
            found = engine.scan(source_path, output_dir)
        except Exception as exc:  # noqa: BLE001 - a broken engine shouldn't kill the whole scan
            logger.error("engine %s failed: %s", engine.name, exc)
            engine_runs.append(EngineRun(engine.name, "crashed", 0, str(exc)))
            continue  # do NOT add crashed engines to engines_used
        engine_runs.append(EngineRun(engine.name, "ran", len(found)))
        engines_used.append(engine.name)
        all_candidates.extend(found)

    if progress_cb:
        progress_cb("hashing and classifying recovered candidates...")

    hashes_by_value: dict[str, list[RecoveredFileCandidate]] = defaultdict(list)
    classifications = []
    for candidate in all_candidates:
        sha256_val, fuzzy_val = _hash_file(candidate.recovered_path)
        candidate.sha256 = sha256_val
        candidate.fuzzy_hash = fuzzy_val
        
        classification = classify(candidate.recovered_path, candidate.suggested_name)
        classifications.append(classification)
        candidate.file_type = classification.file_type
        candidate.confidence_reasons = list(classification.reasons)
        if candidate.sha256:
            hashes_by_value[candidate.sha256].append(candidate)

    for candidate, classification in zip(all_candidates, classifications):
        cross_engine = False
        if candidate.sha256:
            siblings = hashes_by_value[candidate.sha256]
            cross_engine = len({c.source_engine for c in siblings}) > 1
        score, score_reasons = score_candidate(classification, candidate, cross_engine_agreement=cross_engine)
        candidate.confidence_score = score
        candidate.confidence_reasons.extend(score_reasons)

    check_performed = any(r.status == "ran" for r in engine_runs)
    ledger.append_entry(
        action=ACTION_RECOVERY_SCAN,
        target=target_label or source_path,
        payload={
            "check_performed": check_performed,
            "engines_used": engines_used,
            "engines_unavailable": engines_unavailable,
            "engine_runs": [
                {
                    "name": r.name,
                    "status": r.status,
                    "candidates_found": r.candidates_found,
                    "error": r.error,
                }
                for r in engine_runs
            ],
            "candidates_found": len(all_candidates),
            "candidates": [
                {
                    "suggested_name": c.suggested_name,
                    "source_engine": c.source_engine,
                    "file_type": c.file_type,
                    "size_bytes": c.size_bytes,
                    "sha256": c.sha256,
                    "fuzzy_hash": c.fuzzy_hash,
                    "confidence_score": c.confidence_score,
                    "is_fragmented": c.is_fragmented,
                }
                for c in all_candidates
            ],
        },
    )

    return ScanSummary(
        source_path=source_path,
        candidates=all_candidates,
        engines_used=engines_used,
        engines_unavailable=engines_unavailable,
        engine_runs=engine_runs,
    )
