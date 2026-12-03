"""Audit ledger viewer: lists every logged action and can verify the hash chain."""
from __future__ import annotations

import json

from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QMessageBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
    QInputDialog,
)

from app.config.settings import REPORTS_DIR
from app.core.audit.ledger import AuditLedger
from app.core.audit.certificate import CertificateGenerator
from app.core.reporting.report_builder import LedgerExportResult, export_ledger_report
from app.gui.theme import COLORS, mono_font
from app.gui.widgets import file_dialogs
from app.gui.widgets.ui import Badge, Card, EmptyHint, Page, button, hint, style_table
from app.gui.workers import Worker

_COLUMNS = ["ID", "Timestamp (UTC)", "Actor", "Action", "Target", "Entry Hash"]


def _anchor_and_generate_certificate(
    ledger: AuditLedger,
    operator_name: str,
    org_name: str,
    target: str,
    wipe_status: str,
    out_path: str,
    *,
    progress_cb=None,
) -> tuple[str, dict]:
    """Anchor the signed checkpoint with the configured TSA, then build the certificate.

    Runs inside ``Worker`` off the UI thread. Anchoring happens immediately before
    ``generate_json_certificate()`` (with no ``append_entry()`` in between) so the
    certificate reads the freshly anchored checkpoint.
    """
    if progress_cb:
        progress_cb("Requesting external RFC 3161 timestamp anchor...")
    anchor_result = ledger.anchor_checkpoint()
    if progress_cb:
        progress_cb("Generating signed JSON certificate...")
    generator = CertificateGenerator(ledger, operator_name, org_name)
    generator.generate_json_certificate(target, wipe_status, out_path)
    return out_path, anchor_result


class AuditLogView(QWidget):
    def __init__(self, ledger: AuditLedger, parent=None):
        super().__init__(parent)
        self._ledger = ledger
        self._export_worker: Worker | None = None
        self._cert_worker: Worker | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        page = Page(
            "Audit Log",
            "Hash-chained record of every erase and scan. Click a row to see its full details.",
        )
        root.addWidget(page)

        refresh_btn = button("Refresh", icon_name="refresh")
        refresh_btn.clicked.connect(self.refresh)
        page.header_actions.addWidget(refresh_btn)

        verify_btn = button("Verify chain integrity", variant="primary", icon_name="audit")
        verify_btn.clicked.connect(self._verify_chain)
        page.header_actions.addWidget(verify_btn)

        self._cert_btn = button("Generate certificate (Sec. 63-style)", icon_name="certificate")
        self._cert_btn.clicked.connect(self._generate_certificate)
        page.header_actions.addWidget(self._cert_btn)

        self._export_btn = button("Export ledger", icon_name="file-output")
        self._export_btn.clicked.connect(self._export_ledger)
        page.header_actions.addWidget(self._export_btn)

        card = Card("Ledger entries", icon_name="activity")
        self._chain_badge = Badge("Chain unverified", "neutral")
        card.actions.addWidget(self._chain_badge)
        self._count_badge = Badge("0 entries", "neutral")
        card.actions.addWidget(self._count_badge)

        self._table = QTableWidget(0, len(_COLUMNS))
        self._table.setHorizontalHeaderLabels(_COLUMNS)
        self._table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self._table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        style_table(self._table)
        header = self._table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.Stretch)
        self._table.itemSelectionChanged.connect(self._show_selected_payload)
        self._empty = EmptyHint("The audit log is empty.", self._table.viewport())
        card.body.addWidget(self._table)
        page.body.addWidget(card, 1)

        card.body.addWidget(
            hint(
                "Each entry is chained to the previous one with SHA-256 and a ratcheting HMAC tag. "
                "Timestamps come from this computer's clock. Verification detects changes after the fact; "
                "it cannot stop someone with file access from editing the database."
            )
        )

        self.refresh()

    def refresh(self) -> None:
        entries = self._ledger.get_entries()
        self._entries = entries
        self._table.setRowCount(len(entries))
        for row, entry in enumerate(entries):
            values = [
                str(entry.entry_id),
                entry.timestamp,
                entry.actor,
                entry.action,
                entry.target,
                entry.entry_hash[:16] + "...",
            ]
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                if col in (0, 1, 5):
                    item.setFont(mono_font(12))
                    item.setForeground(QColor(COLORS["text_muted"]))
                if col == 5:
                    item.setToolTip(entry.entry_hash)
                self._table.setItem(row, col, item)
        self._count_badge.set(f"{len(entries)} entries", "primary" if entries else "neutral")
        self._empty.setVisible(not entries)
        self._update_chain_badge(self._ledger.verify_chain())

    def _update_chain_badge(self, result) -> None:
        if not result.ok:
            self._chain_badge.set("Chain broken", "danger")
            self._chain_badge.setToolTip(result.reason or "")
            return
        legacy_note = f", {result.untagged_prefix_len} legacy untagged" if result.untagged_prefix_len else ""
        if result.completeness_verified:
            tone = "warning" if result.untagged_prefix_len else "success"
            self._chain_badge.set(f"Verified & complete{legacy_note}", tone)
        else:
            self._chain_badge.set(f"Verified (completeness unknown{legacy_note})", "warning")
        self._chain_badge.setToolTip(result.reason or "Signed checkpoint matches ledger head.")

    def _verify_chain(self) -> None:
        result = self._ledger.verify_chain()
        self._update_chain_badge(result)
        if result.ok:
            completeness = (
                "Completeness verified against signed checkpoint."
                if result.completeness_verified
                else f"Completeness unverified: {result.reason}"
            )
            legacy = (
                f"\nLegacy untagged prefix: {result.untagged_prefix_len} row(s)."
                if result.untagged_prefix_len
                else ""
            )
            QMessageBox.information(
                self, "Chain verified",
                f"Audit chain is intact — {result.entries_checked} entries verified.\n{completeness}{legacy}",
            )
        else:
            QMessageBox.critical(
                self, "Chain verification FAILED",
                f"Tampering detected at entry {result.broken_at_entry_id}:\n{result.reason}",
            )

    def _show_selected_payload(self) -> None:
        row = self._table.currentRow()
        if row < 0 or row >= len(getattr(self, "_entries", [])):
            return
        entry = self._entries[row]
        QMessageBox.information(
            self, f"Entry {entry.entry_id} details",
            json.dumps(entry.payload, indent=2)[:3000],
        )

    def _generate_certificate(self) -> None:
        if self._cert_worker is not None and self._cert_worker.isRunning():
            return

        entries = self._ledger.get_entries()
        if not entries:
            QMessageBox.warning(self, "No entries", "The audit log is empty.")
            return
            
        targets = sorted(list(set(e.target for e in entries)))
        if not targets:
            QMessageBox.warning(self, "No targets", "No targets found in the audit log.")
            return

        target, ok = QInputDialog.getItem(
            self, "Select Target", "Select device/target for the certificate:", targets, 0, False
        )
        if not ok or not target:
            return

        operator_name, ok = QInputDialog.getText(self, "Operator Name", "Enter the operator's name:")
        if not ok or not operator_name:
            return

        org_name, ok = QInputDialog.getText(self, "Organization Name", "Enter the organization's name:")
        if not ok or not org_name:
            return
            
        wipe_status, ok = QInputDialog.getText(self, "Wipe Status", "Enter wipe status as you verified it (e.g. 'Clear - overwrite verified'):", text="Clear - overwrite verified")
        if not ok or not wipe_status:
            return

        out_path = file_dialogs.save_file(
            self, "Save Certificate", f"certificate_{operator_name.replace(' ', '_')}.json", "JSON Files (*.json)"
        )
        if not out_path:
            return

        self._cert_btn.setEnabled(False)
        self._cert_worker = Worker(
            _anchor_and_generate_certificate,
            ledger=self._ledger,
            operator_name=operator_name,
            org_name=org_name,
            target=target,
            wipe_status=wipe_status,
            out_path=out_path,
        )
        self._cert_worker.succeeded.connect(self._on_cert_success)
        self._cert_worker.failed.connect(self._on_cert_failure)
        self._cert_worker.start()

    def _on_cert_success(self, result: tuple[str, dict]) -> None:
        self._cert_btn.setEnabled(True)
        out_path, anchor_result = result
        status = anchor_result.get("status", "unavailable")
        if status == "granted":
            tsa_url = anchor_result.get("tsa_url")
            anchor_line = (
                f"External RFC 3161 timestamp anchor: granted ({tsa_url})"
                if tsa_url
                else "External RFC 3161 timestamp anchor: granted"
            )
        else:
            reason = anchor_result.get("reason") or "unknown reason"
            anchor_line = f"External RFC 3161 timestamp anchor: unavailable ({reason})"
        QMessageBox.information(
            self,
            "Success",
            f"Certificate generated and saved to:\n{out_path}\n\n{anchor_line}",
        )

    def _on_cert_failure(self, error: str) -> None:
        self._cert_btn.setEnabled(True)
        QMessageBox.critical(self, "Error", f"Failed to generate certificate:\n{error}")

    def _export_ledger(self) -> None:
        if self._export_worker is not None and self._export_worker.isRunning():
            return
        self._export_btn.setEnabled(False)
        self._export_worker = Worker(
            export_ledger_report,
            ledger=self._ledger,
            output_dir=REPORTS_DIR,
        )
        self._export_worker.succeeded.connect(self._on_export_success)
        self._export_worker.failed.connect(self._on_export_failure)
        self._export_worker.start()

    def _on_export_success(self, result: LedgerExportResult) -> None:
        self._export_btn.setEnabled(True)
        self.refresh()
        chain_ok = result.report.summary["chain_verification"]["ok"]
        if chain_ok:
            QMessageBox.information(
                self,
                "Ledger exported",
                f"Full ledger exported ({result.report.summary['entries_count']} entries).\n\n"
                f"PDF: {result.pdf_path}\nJSON: {result.json_path}",
            )
        else:
            QMessageBox.warning(
                self,
                "Ledger exported — CHAIN BROKEN",
                f"Full ledger exported, but chain verification FAILED:\n"
                f"{result.report.summary['verification_reason']}\n\n"
                f"PDF: {result.pdf_path}\nJSON: {result.json_path}",
            )

    def _on_export_failure(self, error: str) -> None:
        self._export_btn.setEnabled(True)
        QMessageBox.critical(self, "Export failed", f"Failed to export ledger:\n{error}")
