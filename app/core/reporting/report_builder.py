"""Builds structured Report objects from job results.

Report is deliberately generic (title + summary + sections of rows) so
pdf_report.py and json_report.py only need to know how to render this one
shape, regardless of which module produced it.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from app.config.constants import ACTION_REPORT_EXPORT
from app.core.audit.checkpoint import LedgerCheckpoint
from app.core.audit.ledger import AuditLedger, ChainVerificationResult
from app.core.audit.models import AuditEntry
from app.core.devices.backend_base import DeviceInfo
from app.core.erasure.drive_eraser import DriveEraseResult
from app.core.erasure.post_erase_verification import (
    every_byte_matched,
    readback_ok,
    resolve_post_erase_verdict,
)
from app.core.erasure.file_eraser import BatchEraseResult
from app.core.recovery.confidence import confidence_label
from app.core.recovery.scan_service import ScanSummary, format_incomplete_engines_detail


@dataclass
class ReportSection:
    title: str
    rows: list[dict]


@dataclass
class Report:
    report_id: str
    title: str
    generated_at: str
    report_type: str
    summary: dict
    sections: list[ReportSection] = field(default_factory=list)
    notice: str | None = None


def _new_report_id() -> str:
    return uuid.uuid4().hex[:12]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _format_sampled_fraction(fraction: float | None) -> str:
    if fraction is None:
        return "n/a"
    pct = fraction * 100.0
    if 0.0 < pct < 0.1:
        return f"{pct:.3f}%"
    return f"{pct:.2f}%"


def build_drive_erase_report(result: DriveEraseResult, info: DeviceInfo, recovery_check: ScanSummary | None = None) -> Report:
    passes_rows = [
        {
            "fill_mode": r.fill_mode,
            "result": "PASS" if r.ok else "FAIL",
            "verification_mode": getattr(r, "verification_mode", "not recorded"),
            "sampling_policy": getattr(r, "sampling_policy", "not recorded"),
            "keystream_algorithm": getattr(r, "keystream_algorithm", None) or "n/a",
            "seed_hex": (getattr(r, "seed_hex", None) or "not recorded")[:16],
            "samples_checked": r.samples_checked,
            "sampled_fraction": _format_sampled_fraction(getattr(r, "sampled_fraction", None)),
            "sample_failures": len(r.failures),
            "coverage_upper_bound": (
                f"{r.coverage_upper_bound * 100:.2f}%"
                if getattr(r, "coverage_upper_bound", None) is not None
                else "n/a"
            ),
        }
        for r in result.pass_results
    ]
    summary_dict = {
        "target": info.display_name,
        "target_fingerprint": result.device_fingerprint,
        "size_bytes": info.size_bytes,
        "standard": result.standard_id,
        "simulation_mode": result.simulation_mode,
        "prepare_actions": getattr(result, "prepare_actions", []),
        "passes_detail": [
            {
                "fill_mode": r.fill_mode,
                "verification_mode": getattr(r, "verification_mode", "not recorded"),
                "sampling_policy": getattr(r, "sampling_policy", "not recorded"),
                "target_upper_bound": getattr(r, "target_upper_bound", None),
                "keystream_algorithm": getattr(r, "keystream_algorithm", None),
                "seed_hex": getattr(r, "seed_hex", None) or "not recorded",
                "samples_checked": r.samples_checked,
                "sampled_fraction": getattr(r, "sampled_fraction", None),
                "offsets_checked": getattr(r, "offsets_checked", "not recorded"),
                "total_blocks": getattr(r, "total_blocks", "not recorded"),
                "coverage_upper_bound": getattr(r, "coverage_upper_bound", None),
                "coverage_confidence": getattr(r, "coverage_confidence", None),
                "coverage_statement": getattr(r, "coverage_statement", "not recorded"),
            }
            for r in result.pass_results
        ],
        "coverage_statements": [
            getattr(r, "coverage_statement", None)
            for r in result.pass_results
            if getattr(r, "coverage_statement", None)
        ],
        "result": "CANCELLED" if getattr(result, "cancelled", False) else ("PASS" if result.ok else "FAIL"),
        "error": result.error,
    }
    resolved_verdict = (
        resolve_post_erase_verdict(recovery_check, result)
        if recovery_check is not None
        else None
    )
    if recovery_check is not None:
        summary_dict["post_erase_verification"] = {
            "verdict": resolved_verdict,
            "verdict_engines": "file-recovery engines only (bulk_extractor excluded: false positives on random fill)",
            "readback_ok": readback_ok(recovery_check, result),
            "every_byte_matched": every_byte_matched(recovery_check, result),
            "check_performed": recovery_check.file_check_performed,
            "file_candidates_found": len(recovery_check.file_candidates),
            "engines_used": recovery_check.engines_used,
            "engines_unavailable": recovery_check.engines_unavailable,
            "engines_crashed": recovery_check.engines_crashed,
            "engines_skipped": recovery_check.engines_skipped,
            "engine_runs": [
                {
                    "name": r.name,
                    "status": r.status,
                    "candidates_found": r.candidates_found,
                    "error": r.error,
                }
                for r in recovery_check.engine_runs
            ],
            "candidates_found": len(recovery_check.candidates),
            "candidate_names": [c.suggested_name for c in recovery_check.candidates[:10]],
            "set_aside_as_wipe_fill": [c.suggested_name for c in recovery_check.set_aside],
        }

    notice = (
        "SIMULATION MODE — this run wiped a scratch copy of the selected disk "
        "image; the original source was not modified."
        if result.simulation_mode
        else None
    )
    if recovery_check is not None and resolved_verdict == "readback_failed":
        extra = (
            "The erase or its read-back FAILED, or the scanned copy did not match the fill. "
            "The recovery scan found no files, "
            "but that does NOT show the drive was wiped."
        )
        unfinished = recovery_check.file_engines_crashed + recovery_check.file_engines_skipped
        if unfinished or recovery_check.file_engines_unavailable:
            detail = format_incomplete_engines_detail(unfinished, recovery_check.file_engines_unavailable)
            extra = f"{extra} The scan was also incomplete ({detail})."
        notice = f"{notice} {extra}" if notice else extra
    elif recovery_check is not None and not recovery_check.file_check_performed:
        extra = (
            "Post-erase recovery verification could not be performed (no recovery "
            "engine completed successfully); zero candidates found is NOT evidence of erasure."
        )
        notice = f"{notice} {extra}" if notice else extra
    elif recovery_check is not None and resolved_verdict == "incomplete":
        detail = format_incomplete_engines_detail(
            recovery_check.file_engines_crashed + recovery_check.file_engines_skipped,
            recovery_check.file_engines_unavailable,
        )
        if recovery_check.file_candidates:
            extra = (
                f"Post-erase recovery verification was INCOMPLETE ({detail}); "
                "clean erasure is NOT confirmed across all engines."
            )
        else:
            extra = (
                f"Post-erase recovery verification was INCOMPLETE ({detail}); "
                "remaining engines found no files, so clean erasure is NOT confirmed across all engines."
            )
        notice = f"{notice} {extra}" if notice else extra
    elif recovery_check is not None and resolved_verdict == "clean_sampled":
        extra = (
            "The engines found no files, but only a sample of the target was compared with the "
            "fill. Leftovers in the blocks not read are possible; run a full check before release."
        )
        notice = f"{notice} {extra}" if notice else extra
    elif recovery_check is not None and resolved_verdict == "data_found" and not readback_ok(recovery_check, result):
        extra = "Files were found AND the read-back FAILED: the target does not hold the wipe's fill."
        notice = f"{notice} {extra}" if notice else extra

    if recovery_check is not None and recovery_check.set_aside:
        extra = (
            f"{len(recovery_check.set_aside)} PhotoRec hit(s) were set aside: their bytes "
            "are the fill this wipe wrote. They are listed and not counted as found files."
        )
        notice = f"{notice} {extra}" if notice else extra

    return Report(
        report_id=_new_report_id(),
        title=f"Secure Drive Erasure Certificate — {info.display_name}",
        generated_at=_now(),
        report_type="drive_erasure_certificate",
        summary=summary_dict,
        sections=[ReportSection(title="Overwrite Passes", rows=passes_rows)],
        notice=notice,
    )


def build_file_erase_report(batch: BatchEraseResult) -> Report:
    rows = [
        {
            "path": r.path,
            "result": "PASS" if r.ok else "FAIL",
            "bytes_overwritten": r.bytes_overwritten,
            "metadata_cleared": r.metadata_cleared,
            "error": r.error,
        }
        for r in batch.results
    ]
    return Report(
        report_id=_new_report_id(),
        title="Secure File & Folder Erasure Report",
        generated_at=_now(),
        report_type="file_erasure_report",
        summary={
            "files_processed": len(batch.results),
            "files_succeeded": len(batch.results) - len(batch.failed),
            "files_failed": len(batch.failed),
            "result": "PASS" if batch.ok else "FAIL",
        },
        sections=[ReportSection(title="Files", rows=rows)],
        notice=(
            "In-place overwrite is best-effort logical erasure. On SSDs and "
            "copy-on-write filesystems (e.g. APFS), wear-leveling/CoW may mean the "
            "original physical blocks were not overwritten — see docs/claims.md."
        ),
    )


def build_recovery_report(scan: ScanSummary) -> Report:
    rows = [
        {
            "suggested_name": c.suggested_name,
            "source_engine": c.source_engine,
            "file_type": c.file_type,
            "size_bytes": c.size_bytes,
            "sha256": c.sha256,
            "confidence_score": c.confidence_score,
            "confidence_label": confidence_label(c.confidence_score or 0),
            "fragmented": c.is_fragmented,
        }
        for c in scan.candidates
    ]
    return Report(
        report_id=_new_report_id(),
        title=f"Forensic Recovery Report — {scan.source_path}",
        generated_at=_now(),
        report_type="recovery_forensic_report",
        summary={
            "source": scan.source_path,
            "engines_used": scan.engines_used,
            "engines_unavailable": scan.engines_unavailable,
            "candidates_found": len(scan.candidates),
        },
        sections=[ReportSection(title="Recovered File Candidates", rows=rows)],
        notice=(
            "This report may reference evidentiary data. Recovered files and this "
            "report should not be modified once generated; confidence scores are a "
            "heuristic triage aid, not a certified probability."
        ),
    )


@dataclass(frozen=True)
class LedgerExportResult:
    report: Report
    json_path: Path
    pdf_path: Path
    audit_entry: AuditEntry


def _compact_value(value: object) -> str:
    if isinstance(value, list):
        if len(value) <= 3 and all(isinstance(v, (str, int, float, bool)) for v in value):
            return "[" + ", ".join(str(v) for v in value) + "]"
        return f"<{len(value)} items>"
    if isinstance(value, dict):
        return f"<{len(value)} keys>"
    text = str(value)
    if len(text) > 48:
        return text[:45] + "..."
    return text


def _summarize_payload(payload: dict, max_len: int = 160) -> str:
    if not payload:
        return "(empty)"
    parts = [f"{k}={_compact_value(v)}" for k, v in payload.items()]
    joined = ", ".join(parts)
    if len(joined) > max_len:
        return joined[: max_len - 3] + "..."
    return joined


def _format_checkpoint_summary(cp: LedgerCheckpoint | None) -> tuple[str, dict]:
    if cp is None:
        return (
            "none (completeness unverified)",
            {
                "present": False,
                "status": "no signed checkpoint found (completeness against truncation unverified)",
            },
        )
    sig_valid = cp.verify_signature()
    anchor = cp.anchor if isinstance(cp.anchor, dict) else None
    anchor_status = anchor.get("status") if anchor else "not_anchored"
    if not sig_valid:
        label = "signature_invalid"
    elif anchor_status == "granted":
        label = "signed_valid (externally anchored)"
    else:
        label = "signed_valid (local only, not externally anchored)"
    return label, {
        "present": True,
        "signature_valid": sig_valid,
        "entry_count": cp.entry_count,
        "head_hash": cp.head_hash,
        "issued_at": cp.issued_at,
        "public_key_ed25519": cp.public_key,
        "signature_ed25519": cp.signature,
        "external_anchor_status": anchor_status,
        "external_anchor": anchor if anchor else {"status": "not_anchored"},
    }


def _ledger_limitations(chain: ChainVerificationResult, cp: LedgerCheckpoint | None) -> list[str]:
    limitations = [
        "Same-machine software audit log: entry timestamps come from the local system clock "
        "(unless externally anchored via RFC 3161), and verification detects tampering after "
        "the fact — anyone with access to the ledger database and local keystore or fallback "
        "key files can rewrite entries and recompute keys and checkpoints.",
        "Not a PKI: any Ed25519 checkpoint key is generated locally on this machine with no "
        "certificate authority binding the key to an operator or organization. This PDF/JSON "
        "export is a point-in-time report snapshot, not a legally certified or CA-signed record.",
    ]
    if cp is None:
        limitations.append(
            "No signed ledger checkpoint was present at export time; completeness against "
            "log truncation is unverified."
        )
    elif not cp.verify_signature():
        limitations.append(
            "The stored ledger checkpoint signature is INVALID; completeness cannot be trusted."
        )
    elif cp.anchor and cp.anchor.get("status") == "granted":
        limitations.append(
            "The signed ledger checkpoint carries an external RFC 3161 timestamp token "
            "(independently verifiable with the TSA CA certificate)."
        )
    else:
        limitations.append(
            "The signed ledger checkpoint is locally signed only (not externally "
            "timestamp-anchored); a reinstall or new machine loses the local keystore checkpoint."
        )
    if not chain.ok:
        limitations.insert(
            0,
            "Chain verification FAILED at export time: this ledger is BROKEN and must not be "
            "trusted as valid or complete.",
        )
    return limitations


def _ledger_notice(chain: ChainVerificationResult, entry_count: int) -> str:
    if not chain.ok:
        where = f" at entry {chain.broken_at_entry_id}" if chain.broken_at_entry_id is not None else ""
        return (
            f"AUDIT CHAIN BROKEN{where}: {chain.reason} — this ledger failed integrity "
            f"verification and MUST NOT be trusted as valid or complete. "
            f"Same-machine software audit log; not a PKI."
        )
    if entry_count == 0:
        return "Audit ledger is empty (0 entries). Same-machine software audit log (local clock, local keystore); not a PKI."
    if not chain.completeness_verified:
        return (
            f"Audit chain is internally consistent ({chain.entries_checked} entries), but "
            f"completeness against truncation is unverified ({chain.reason}). "
            f"Same-machine software audit log; not a PKI."
        )
    return (
        f"Audit chain verified ({chain.entries_checked} entries) against local signed checkpoint. "
        f"Same-machine software audit log (local clock, local keystore); not a PKI."
    )


def build_ledger_report(
    ledger: AuditLedger,
    *,
    actor: str = "user",
    log_export: bool = True,
) -> Report:
    """Build a Report covering every entry in the audit ledger and its verification status.

    Self-logging snapshot choice: when ``log_export`` is True, this function appends an
    ``ACTION_REPORT_EXPORT`` entry via ``ledger.append_entry()``, and the exported report
    deliberately captures the ledger snapshot *before* that export entry is appended.
    Snapshotting and running ``verify_chain()`` first avoids a circular hash-chain dependency
    and prevents ``append_entry()`` from overwriting a prior signed checkpoint before a
    truncated ledger can be detected and reported as broken.
    """
    entries = ledger.get_entries()
    chain = ledger.verify_chain()
    cp = ledger.current_checkpoint()

    rows = [
        {
            "entry_id": e.entry_id,
            "timestamp": e.timestamp,
            "actor": e.actor,
            "action": e.action,
            "target": e.target,
            "prev_hash": e.prev_hash,
            "entry_hash": e.entry_hash,
            "payload_summary": _summarize_payload(e.payload),
        }
        for e in entries
    ]

    checkpoint_label, checkpoint_summary = _format_checkpoint_summary(cp)
    limitations = _ledger_limitations(chain, cp)
    if chain.reason:
        verification_reason = chain.reason
    elif chain.ok and chain.completeness_verified:
        verification_reason = "All entry hashes, HMAC tags, and signed checkpoint match."
    elif chain.ok:
        verification_reason = "Hash chain and MAC tags verified; completeness unverified."
    else:
        verification_reason = "Chain verification failed."

    report_id = _new_report_id()
    title = "Full Audit Ledger Export" if chain.ok else "Full Audit Ledger Export — CHAIN BROKEN"
    report = Report(
        report_id=report_id,
        title=title,
        generated_at=_now(),
        report_type="audit_ledger_export",
        summary={
            "chain_status": "INTACT" if chain.ok else "BROKEN",
            "entries_count": len(entries),
            "entries_checked": chain.entries_checked,
            "completeness_verified": chain.completeness_verified,
            "broken_at_entry_id": chain.broken_at_entry_id,
            "verification_reason": verification_reason,
            "untagged_prefix_len": chain.untagged_prefix_len,
            "checkpoint_status": checkpoint_label,
            "chain_verification": {
                "ok": chain.ok,
                "status": "intact" if chain.ok else "broken",
                "entries_checked": chain.entries_checked,
                "broken_at_entry_id": chain.broken_at_entry_id,
                "untagged_prefix_len": chain.untagged_prefix_len,
                "completeness_verified": chain.completeness_verified,
                "reason": verification_reason,
            },
            "checkpoint": checkpoint_summary,
            "limitations": limitations,
        },
        sections=[ReportSection(title="Ledger Entries", rows=rows)],
        notice=_ledger_notice(chain, len(entries)),
    )

    if log_export:
        ledger.append_entry(
            ACTION_REPORT_EXPORT,
            target=f"audit_ledger:{report_id}",
            payload={
                "report_id": report_id,
                "report_type": report.report_type,
                "entries_exported": len(entries),
                "chain_ok": chain.ok,
                "completeness_verified": chain.completeness_verified,
            },
            actor=actor,
        )

    return report


def export_ledger_report(
    ledger: AuditLedger,
    output_dir: Path | str,
    *,
    actor: str = "user",
    progress_cb: Callable[..., None] | None = None,
) -> LedgerExportResult:
    """Build a full-ledger Report, write JSON + PDF to ``output_dir``, and log the export.

    Like ``build_ledger_report``, this snapshots and verifies the ledger *before* appending
    the ``ACTION_REPORT_EXPORT`` audit entry (see ``build_ledger_report`` docstring).
    """
    from app.core.reporting.json_report import save_json
    from app.core.reporting.pdf_report import render_pdf

    if progress_cb:
        progress_cb("Verifying audit chain and snapshotting ledger...")
    report = build_ledger_report(ledger, actor=actor, log_export=False)
    base = Path(output_dir) / f"audit_ledger_{report.report_id}"
    if progress_cb:
        progress_cb("Writing JSON and PDF ledger export...")
    json_path = save_json(report, str(base.with_suffix(".json")))
    pdf_path = render_pdf(report, str(base.with_suffix(".pdf")))
    if progress_cb:
        progress_cb("Logging export to audit ledger...")
    entry = ledger.append_entry(
        ACTION_REPORT_EXPORT,
        target=f"audit_ledger:{report.report_id}",
        payload={
            "report_id": report.report_id,
            "report_type": report.report_type,
            "entries_exported": report.summary["entries_count"],
            "chain_ok": report.summary["chain_verification"]["ok"],
            "completeness_verified": report.summary["completeness_verified"],
            "json_path": str(json_path),
            "pdf_path": str(pdf_path),
        },
        actor=actor,
    )
    return LedgerExportResult(report=report, json_path=json_path, pdf_path=pdf_path, audit_entry=entry)
