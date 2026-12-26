"""BSA 2023 Section 63-style JSON certificate generator."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from app.config.constants import ACTION_FIRMWARE_SANITIZE, ACTION_POST_ERASE_VERIFICATION
from app.core.audit.ledger import AuditLedger
from app.core.audit.signing import CertificateSigner
from app.core.recovery.scan_service import ScanSummary, format_incomplete_engines_detail

_BASE_LIMITATIONS_COMMON = [
    "Structure is modelled on the BSA 2023 Section 63 certificate (custodian + "
    "audit trail); it has not been reviewed by a legal professional and is not "
    "by itself admissible evidence.",
    "On SSDs and copy-on-write filesystems, overwrite does not guarantee the "
    "original physical blocks were destroyed.",
]

_NO_PURGE_LIMITATION = (
    "Erasure is software overwrite (NIST SP 800-88 Clear level at most). No "
    "Purge-level or firmware sanitize command (ATA/NVMe, IEEE 2883) was executed."
)

_UNSIGNED_LIMITATION = (
    "integrity_digest is an unkeyed SHA-384 digest: it detects accidental or "
    "naive edits, but anyone can recompute it. It is not a digital signature "
    "('cryptography' package was not available when this certificate was generated)."
)

_SIGNED_NO_KEYSTORE_LIMITATION = (
    "integrity_digest is signed with Ed25519 (signature_ed25519), verifiable "
    "with the embedded public_key_ed25519 and no access to this machine. The "
    "private key came from a private key file, not the OS keystore, on the "
    "machine that generated this certificate — see keystore.py. Anyone with "
    "access to that data directory could forge both certificates and checkpoints."
)

_SIGNED_LIMITATION = (
    "integrity_digest is signed with Ed25519 (signature_ed25519), verifiable "
    "with the embedded public_key_ed25519 and no access to this machine or its "
    "OS keystore. This proves the certificate was not altered after signing and "
    "that it came from whoever holds this machine's keystore-protected private "
    "key — it does not certify that machine's or that operator's identity; "
    "there is no certificate authority binding the public key to a person."
)


def _format_pass_for_certificate(p: dict) -> dict:
    return {
        "fill_mode": p.get("fill_mode", "not recorded"),
        "ok": p.get("ok"),
        "samples_checked": p.get("samples_checked", "not recorded"),
        "sampled_fraction": p.get("sampled_fraction", "not recorded"),
        "sampling_policy": p.get("sampling_policy", "not recorded"),
        "target_upper_bound": p.get("target_upper_bound", "not recorded"),
        "offsets_checked": p.get("offsets_checked", "not recorded"),
        "seed_hex": p.get("seed_hex", "not recorded"),
        "keystream_algorithm": p.get("keystream_algorithm", "not recorded"),
        "verification_mode": p.get("verification_mode", "not recorded"),
        "failures": p.get("failures", "not recorded"),
        "total_blocks": p.get("total_blocks", "not recorded"),
        "coverage_upper_bound": p.get("coverage_upper_bound", "not recorded"),
        "coverage_confidence": p.get("coverage_confidence", "not recorded"),
        "coverage_statement": p.get("coverage_statement", "not recorded"),
    }


class CertificateGenerator:
    """Generates a JSON erasure/recovery certificate, structured after BSA Section 63."""

    def __init__(self, ledger: AuditLedger, operator_name: str, org_name: str, signer: CertificateSigner | None = None):
        self.ledger = ledger
        self.operator_name = operator_name
        self.org_name = org_name
        self._signer = signer if signer is not None else CertificateSigner()

    def generate_json_certificate(self, target_device: str, wipe_status: str, out_path: Path) -> dict:
        entries = self.ledger.get_entries()
        device_entries = [e for e in entries if e.target == target_device]
        chain = self.ledger.verify_chain()
        cp = self.ledger.current_checkpoint()

        trail = []
        for e in device_entries:
            item = {
                "entry_id": e.entry_id,
                "action": e.action,
                "timestamp": e.timestamp,
                "entry_hash": e.entry_hash,
                "result": e.payload.get("result"),
                "standard": e.payload.get("standard"),
                "candidates_found": e.payload.get("candidates_found"),
                "engines_used": e.payload.get("engines_used"),
                "erase_entry_id": e.payload.get("erase_entry_id"),
            }
            if "passes" in e.payload:
                item["passes"] = [_format_pass_for_certificate(p) for p in e.payload.get("passes") or []]
            if "prepare_actions" in e.payload:
                item["prepare_actions"] = e.payload.get("prepare_actions")
            if e.action == ACTION_POST_ERASE_VERIFICATION:
                item["verdict"] = e.payload.get("verdict", "unknown")
                item["check_performed"] = e.payload.get("check_performed")
                item["engine_runs"] = e.payload.get("engine_runs")
                for optional_key in (
                    "engines_unavailable",
                    "engines_crashed",
                    "engines_skipped",
                    "scan_source",
                    "imaging_skipped_reason",
                    "scanned_image_sha256",
                    "scanned_image_deleted",
                    "readback_ok",
                    "every_byte_matched",
                    "copy_check",
                ):
                    if optional_key in e.payload:
                        item[optional_key] = e.payload.get(optional_key)
            if e.action == ACTION_FIRMWARE_SANITIZE:
                item["method"] = e.payload.get("method")
                item["sanitize_log"] = e.payload.get("sanitize_log")
                item["post_sanitize_readback"] = e.payload.get("post_sanitize_readback")
            trail.append(item)

        if cp is not None:
            anchor = cp.anchor
            external_anchor = (
                {
                    "status": anchor.get("status"),
                    "tsa_url": anchor.get("tsa_url"),
                    "timestamp": anchor.get("timestamp"),
                    "hash": anchor.get("hash"),
                    "rfc3161_der_b64": anchor.get("rfc3161_der_b64"),
                }
                if anchor
                else {"status": "not_anchored"}
            )
            checkpoint_block = {
                "entry_count": cp.entry_count,
                "head_hash": cp.head_hash,
                "issued_at": cp.issued_at,
                "signature_ed25519": cp.signature,
                "public_key_ed25519": cp.public_key,
                "external_anchor": external_anchor,
            }
        else:
            checkpoint_block = None

        cert_data = {
            "certificate_id": f"CERT-{hashlib.sha256(datetime.now(timezone.utc).isoformat().encode()).hexdigest()[:12].upper()}",
            "issue_date": datetime.now(timezone.utc).isoformat(),
            "format": "Modelled on BSA 2023 Section 63 certificate structure (not legally reviewed)",
            "operator": {
                "name": self.operator_name,
                "organization": self.org_name,
            },
            "device": {
                "target": target_device,
                "status_as_entered_by_operator": wipe_status,
            },
            "audit_chain_verified_at_issue": {
                "ok": chain.ok,
                "entries_checked": chain.entries_checked,
                "untagged_prefix_len": chain.untagged_prefix_len,
                "completeness_verified": chain.completeness_verified,
                "reason": chain.reason,
            },
            "ledger_checkpoint": checkpoint_block,
            "audit_trail": trail,
        }

        limitations = list(_BASE_LIMITATIONS_COMMON)
        passed_fw = [
            e
            for e in device_entries
            if e.action == ACTION_FIRMWARE_SANITIZE and e.payload.get("result") == "PASS"
        ]
        failed_fw = [
            e
            for e in device_entries
            if e.action == ACTION_FIRMWARE_SANITIZE and e.payload.get("result") != "PASS"
        ]
        if passed_fw:
            limitations.append(
                "A firmware sanitize command (%s) was executed and logged; the "
                "drive reported completion. This tool cannot independently "
                "confirm the controller erased blocks not addressable through "
                "the host interface." % passed_fw[-1].payload.get("method", "unknown")
            )
        elif failed_fw:
            limitations.append(
                "A firmware sanitize command (%s) was attempted but did not "
                "complete successfully. No Purge-level sanitization can be claimed."
                % failed_fw[-1].payload.get("method", "unknown")
            )
        else:
            limitations.append(_NO_PURGE_LIMITATION)

        if cp is None:
            limitations.append(
                "No signed ledger checkpoint was present when this certificate was "
                "generated; audit log completeness against truncation is unverified."
            )
        elif cp.anchor and cp.anchor.get("status") == "granted":
            limitations.append(
                "The ledger checkpoint carries an external RFC 3161 timestamp token "
                "(verifiable independently with the TSA CA certificate)."
            )
        else:
            limitations.append(
                "The ledger checkpoint is locally signed only (not externally "
                "timestamp-anchored); a reinstall or new machine loses the local keystore copy."
            )

        if any(
            e.action == ACTION_POST_ERASE_VERIFICATION and e.payload.get("verdict") == "not_performed"
            for e in device_entries
        ):
            limitations.append(
                "Post-erase recovery verification could not be performed (no recovery "
                "engine completed successfully); zero candidates is not evidence of erasure."
            )

        if any(
            e.action == ACTION_POST_ERASE_VERIFICATION and e.payload.get("verdict") == "readback_failed"
            for e in device_entries
        ):
            limitations.append(
                "The erase or its read-back failed, or the scanned copy did not match the fill; "
                "the recovery scan found no files, "
                "but that does not show the drive was wiped."
            )

        incomplete_entries = [
            e
            for e in device_entries
            if e.action == ACTION_POST_ERASE_VERIFICATION and e.payload.get("verdict") == "incomplete"
        ]
        if incomplete_entries:
            unfinished_names: list[str] = []
            unavailable_names: list[str] = []
            for e in incomplete_entries:
                runs = e.payload.get("engine_runs") or []
                run_unfinished = [
                    r.get("name")
                    for r in runs
                    if isinstance(r, dict)
                    and r.get("status") in ("crashed", "skipped")
                    and r.get("name") not in ScanSummary._NON_VERDICT_ENGINES
                ]
                run_unavailable = [
                    r.get("name")
                    for r in runs
                    if isinstance(r, dict)
                    and r.get("status") == "unavailable"
                    and r.get("name") not in ScanSummary._NON_VERDICT_ENGINES
                ]
                if not run_unfinished and not run_unavailable:
                    run_unfinished = [
                        n
                        for n in (
                            list(e.payload.get("engines_crashed") or [])
                            + list(e.payload.get("engines_skipped") or [])
                        )
                        if n not in ScanSummary._NON_VERDICT_ENGINES
                    ]
                    run_unavailable = [
                        n
                        for n in (e.payload.get("engines_unavailable") or [])
                        if n not in ScanSummary._NON_VERDICT_ENGINES
                    ]
                for n in run_unfinished:
                    if n and n not in unfinished_names:
                        unfinished_names.append(n)
                for n in run_unavailable:
                    if n and n not in unavailable_names:
                        unavailable_names.append(n)
            detail = format_incomplete_engines_detail(unfinished_names, unavailable_names)
            limitations.append(
                f"Post-erase check incomplete: {detail}; "
                "zero candidates from remaining engines is not evidence of a clean wipe across all engines."
            )

        if any(
            e.action == ACTION_POST_ERASE_VERIFICATION and e.payload.get("verdict") == "clean_sampled"
            for e in device_entries
        ):
            limitations.append(
                "The post-erase scan found no files, but only a sample of the target was compared "
                "with the fill; leftovers in the blocks not read are possible."
            )

        if any(
            e.action == ACTION_POST_ERASE_VERIFICATION
            and e.payload.get("verdict") == "data_found"
            and e.payload.get("readback_ok") is False
            for e in device_entries
        ):
            limitations.append("Files were found after the erase, and its read-back also failed.")

        set_aside = sum(
            e.payload.get("set_aside_as_wipe_fill", 0)
            for e in device_entries
            if e.action == ACTION_POST_ERASE_VERIFICATION
        )
        if set_aside:
            limitations.append(
                f"{set_aside} PhotoRec hit(s) were set aside because their bytes are the wipe's own "
                "fill; the ledger lists each with its byte runs."
            )

        if not self._signer.available:
            limitations.append(_UNSIGNED_LIMITATION)
        elif self._signer.key_backed_by_os_keystore:
            limitations.append(_SIGNED_LIMITATION)
        else:
            limitations.append(_SIGNED_NO_KEYSTORE_LIMITATION)

        cert_data["limitations"] = limitations

        cert_json = json.dumps(cert_data, sort_keys=True)
        digest = hashlib.sha384(cert_json.encode("utf-8")).hexdigest()
        signature = self._signer.sign(digest.encode("ascii"))

        final_cert = {
            "certificate": cert_data,
            "integrity_digest": digest,
            "integrity_digest_algorithm": "SHA-384 over sorted certificate JSON",
            "signature_ed25519": signature,
            "public_key_ed25519": self._signer.public_key_b64(),
            "signature_algorithm": (
                "Ed25519 over integrity_digest, verifiable offline with public_key_ed25519"
                if signature is not None
                else "UNSIGNED — 'cryptography' package was not available at generation time"
            ),
        }

        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(final_cert, f, indent=4)

        return final_cert
