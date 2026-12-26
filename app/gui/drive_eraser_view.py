"""Secure Drive Eraser tab: pick a safe target, pick a standard, confirm, erase, verify, report."""
from __future__ import annotations

import html
from pathlib import Path
import shutil
import threading
import time

from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QMessageBox,
    QVBoxLayout,
    QWidget,
)

from app.config.settings import REPORTS_DIR
from app.core.audit.ledger import AuditLedger
from app.core.devices.enumerator import disk_image_info, get_backend, list_devices, raw_access_problem
from app.core.devices.fingerprint import fingerprint
from app.core.devices.safety import classify_target
from app.core.erasure.drive_eraser import DriveEraseResult, run_drive_erase
from app.core.erasure.firmware_sanitize import (
    FirmwareSanitizeResult,
    SecurityFreezeLockError,
    UnsupportedPlatformError,
    check_security_freeze_lock,
    execute_ata_secure_erase,
    execute_nvme_sanitize,
)
from app.core.erasure.post_erase_verification import VerifiedDriveEraseResult, run_verified_drive_erase
from app.core.erasure.standards import list_standards
from app.core.recovery.scan_service import format_incomplete_engines_detail
from app.core.reporting.json_report import save_json
from app.core.reporting.pdf_report import render_pdf
from app.core.reporting.report_builder import build_drive_erase_report
from app.gui.widgets import file_dialogs
from app.gui.widgets.confirm_dialog import ConfirmDestructiveDialog
from app.gui.widgets.device_table import DeviceTable
from app.gui.widgets.progress_panel import ProgressPanel
from app.gui.widgets.ui import Callout, Card, Page, button, field_label
from app.gui.workers import Worker
from app.utils.logging_setup import get_logger

logger = get_logger(__name__)


class DriveEraserView(QWidget):
    def __init__(self, ledger: AuditLedger, parent=None):
        super().__init__(parent)
        self._ledger = ledger
        self._backend = get_backend()
        self._worker: Worker | None = None
        self._cancel_event: threading.Event | None = None
        self._quitting: bool = False
        self._selected_image_path: str | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        page = Page(
            "Drive Eraser",
            "Overwrite an entire removable drive or disk image, verify the result, and generate a report. "
            "The system/boot drive is always blocked.",
        )
        root.addWidget(page)

        refresh_btn = button("Refresh devices", icon_name="refresh")
        refresh_btn.clicked.connect(self._refresh_devices)
        page.header_actions.addWidget(refresh_btn)

        pick_image_btn = button("Select disk image file…", icon_name="disc")
        pick_image_btn.clicked.connect(self._pick_disk_image)
        page.header_actions.addWidget(pick_image_btn)

        targets = Card(
            "Targets",
            "Select one row marked Safe to erase. Rows marked Blocked can never be erased.",
            icon_name="hard-drive",
        )
        self._table = DeviceTable()
        self._table.setMinimumHeight(170)
        self._table.itemSelectionChanged.connect(self._on_table_selection_changed)
        targets.body.addWidget(self._table)
        page.body.addWidget(targets, 3)

        lower = QHBoxLayout()
        lower.setSpacing(16)

        options = Card("Wipe options", icon_name="layers")
        options.body.addWidget(field_label("Wipe standard"))
        self._standard_combo = QComboBox()
        for standard in list_standards():
            self._standard_combo.addItem(standard.display_name, userData=standard.id)
        options.body.addWidget(self._standard_combo)

        self._simulation_checkbox = QCheckBox("Simulation mode (wipe a scratch copy, not the original)")
        self._simulation_checkbox.setChecked(True)
        options.body.addWidget(self._simulation_checkbox)

        self._full_verify_checkbox = QCheckBox("Full verification (read every block — slow)")
        self._full_verify_checkbox.setChecked(False)
        options.body.addWidget(self._full_verify_checkbox)

        self._simulation_on_note = Callout(
            "Simulation is <b>ON</b>: a scratch copy of a disk image is wiped, the original stays untouched.",
            tone="warning",
            icon_name="flask",
        )
        self._simulation_off_note = Callout(
            "Simulation is <b>OFF</b>: the selected target will be <b>really</b> overwritten.",
            tone="danger",
        )
        options.body.addWidget(self._simulation_on_note)
        options.body.addWidget(self._simulation_off_note)
        self._simulation_checkbox.toggled.connect(self._update_simulation_note)
        self._update_simulation_note(self._simulation_checkbox.isChecked())
        options.body.addStretch()

        erase_btn = button("Erase selected target", variant="danger", icon_name="trash", large=True)
        erase_btn.clicked.connect(self._start_erase)
        options.body.addWidget(erase_btn)
        
        advanced = Card("Advanced", icon_name="shield-alert")
        self._firmware_btn = button("Firmware sanitize (purge)…", variant="danger", icon_name="trash")
        self._firmware_btn.clicked.connect(self._start_firmware_sanitize)
        self._firmware_btn.setEnabled(False)
        advanced.body.addWidget(self._firmware_btn)
        
        options_layout = QVBoxLayout()
        options_layout.addWidget(options)
        options_layout.addWidget(advanced)
        options_layout.addStretch()
        
        lower.addLayout(options_layout, 2)

        progress_card = Card("Progress", icon_name="activity")
        self._verification_callout = Callout(
            "<b>Post-erase verification could not be performed</b> (no recovery engine completed). "
            "Zero recovered candidates is not evidence of erasure.",
            tone="warning",
            icon_name="alert",
        )
        self._verification_callout.setVisible(False)
        progress_card.body.addWidget(self._verification_callout)
        self._progress = ProgressPanel()
        progress_card.body.addWidget(self._progress)
        lower.addWidget(progress_card, 3)

        page.body.addLayout(lower, 2)

        self._refresh_devices()

    def _update_simulation_note(self, simulation_on: bool) -> None:
        self._simulation_on_note.setVisible(simulation_on)
        self._simulation_off_note.setVisible(not simulation_on)

    def _refresh_devices(self) -> None:
        try:
            devices = list_devices()
        except Exception as exc:
            logger.error("device enumeration failed: %s", exc)
            devices = []
        if self._selected_image_path:
            devices = [disk_image_info(self._selected_image_path)] + devices
        self._table.set_devices(devices, self._backend)

    def _pick_disk_image(self) -> None:
        path = file_dialogs.open_file(self, "Select disk image file", "Disk images (*.img *.dd *.dmg);;All files (*)")
        if path:
            self._selected_image_path = path
            self._refresh_devices()

    def _start_erase(self) -> None:
        info = self._table.selected_device()
        if info is None:
            QMessageBox.warning(self, "No target selected", "Select a device or disk image from the table first.")
            return

        verdict = classify_target(info, self._backend)
        if not verdict.allowed:
            QMessageBox.critical(self, "Target refused", f"This target cannot be erased: {verdict.reason}")
            return

        if not info.is_disk_image:
            if self._simulation_checkbox.isChecked():
                QMessageBox.information(
                    self, "Simulation mode is on",
                    "Simulation mode only works with disk image files. To erase a real drive, "
                    "turn Simulation mode off explicitly — or select a disk image instead.",
                )
                return
            problem = raw_access_problem(info.path, write=True)
            if problem:
                QMessageBox.warning(self, "Not enough permissions", problem)
                return

        confirm_token = fingerprint(info)[:8]
        warning = (
            f"You are about to irreversibly erase:\n\n{info.display_name} ({info.path})\n\n"
            f"Standard: {self._standard_combo.currentText()}\n"
            f"Simulation mode: {'ON — a scratch copy will be wiped, original untouched' if self._simulation_checkbox.isChecked() else 'OFF — this is a REAL wipe'}"
        )
        if not ConfirmDestructiveDialog.confirm(self, warning, confirm_token):
            return

        standard_id = self._standard_combo.currentData()
        simulation_mode = self._simulation_checkbox.isChecked()
        verify_fraction = 1.0 if self._full_verify_checkbox.isChecked() else None

        self._quitting = False
        self._cancel_event = threading.Event()
        self._verification_callout.setVisible(False)
        self._progress.start(f"Erasing {info.display_name}...")
        self._worker = Worker(
            run_verified_drive_erase,
            info=info,
            backend=self._backend,
            standard_id=standard_id,
            ledger=self._ledger,
            simulation_mode=simulation_mode,
            user_confirmed=True,
            verify_fraction=verify_fraction,
            image_before_scan=True,
            cancel_event=self._cancel_event,
        )
        self._worker.progress.connect(self._on_progress)
        self._worker.succeeded.connect(lambda result: self._on_success(result, info))
        self._worker.failed.connect(self._on_failure)
        self._worker.start()

    def erase_running(self) -> bool:
        return self._worker is not None and self._worker.isRunning()

    def request_cancel(self, *, quitting: bool = True) -> threading.Event | None:
        if quitting:
            self._quitting = True
        if self._cancel_event is not None:
            self._cancel_event.set()
        self._progress.log("Stopping…")
        return self._cancel_event

    def wait_for_worker(self, timeout_s: float | None = None) -> bool:
        worker = self._worker
        if worker is None or not worker.isRunning():
            return True
        deadline = None if timeout_s is None else (time.monotonic() + timeout_s)
        while worker.isRunning():
            if worker.wait(50):
                break
            QApplication.processEvents()
            if deadline is not None and time.monotonic() >= deadline:
                return False
        QApplication.processEvents()
        return True

    def _on_progress(self, message: str) -> None:
        self._progress.log(message)

    def _on_success(self, result: VerifiedDriveEraseResult, info) -> None:
        if result.erase.ok:
            status = "PASS"
        elif getattr(result.erase, "cancelled", False):
            status = f"CANCELLED: {result.erase.error}"
        else:
            status = f"FAIL: {result.erase.error}"
        self._progress.finish(f"Erase complete — {status}")

        report = build_drive_erase_report(result.erase, info, result.recovery_check)
        base = REPORTS_DIR / f"drive_erase_{report.report_id}"
        save_json(report, str(base.with_suffix(".json")))
        render_pdf(report, str(base.with_suffix(".pdf")))

        msg_text = f"Verification PASSED.\nReport saved to {base}.pdf"
        readback_failed = result.recovery_check is not None and result.verdict == "readback_failed"
        not_performed = (
            not readback_failed
            and result.recovery_check is not None
            and (result.verdict == "not_performed" or not result.check_performed)
        )
        incomplete = result.recovery_check is not None and result.verdict == "incomplete"
        triage = result.recovery_check is not None and result.verdict == "triage"
        incomplete_detail = ""
        if incomplete and result.recovery_check is not None:
            incomplete_detail = format_incomplete_engines_detail(
                result.recovery_check.file_engines_crashed + result.recovery_check.file_engines_skipped,
                result.recovery_check.file_engines_unavailable,
            )
        if readback_failed:
            self._verification_callout.label.setText(
                "<b>The erase or its read-back failed.</b> The recovery scan found no files, "
                "but that does not show the drive was wiped. Erase it again or replace it."
            )
        elif not_performed:
            self._verification_callout.label.setText(
                "<b>Post-erase verification could not be performed</b> (no recovery engine completed). "
                "Zero recovered candidates is not evidence of erasure."
            )
        elif incomplete:
            self._verification_callout.label.setText(
                f"<b>Post-erase verification incomplete</b> ({html.escape(incomplete_detail)}). "
                "Zero recovered candidates from remaining engines does not confirm a clean wipe across all engines."
            )
        elif triage:
            self._verification_callout.label.setText(
                "<b>Post-erase check needs triage.</b> PhotoRec carved candidates whose bytes could not be "
                "compared with the fill, although every block of the final pass matched on read-back. "
                "Review the candidates before relying on this wipe."
            )
        self._verification_callout.setVisible(readback_failed or not_performed or incomplete or triage)
        if result.erase.ok and result.recovery_check is not None:
            if not_performed:
                msg_text += "\n\nIndependent recovery verification: COULD NOT BE PERFORMED (no recovery engine completed)."
            elif incomplete:
                msg_text += f"\n\nIndependent recovery verification: INCOMPLETE ({incomplete_detail})."
            elif triage:
                msg_text += (
                    "\n\nIndependent recovery check: TRIAGE (PhotoRec-only candidates that could not be compared "
                    "with the fill, after a full exact read-back; review them)."
                )
            elif not result.recovery_check.file_candidates:
                msg_text += "\n\nIndependent recovery check: 0 files recoverable."
            if result.recovery_check.set_aside:
                msg_text += (
                    f"\n{len(result.recovery_check.set_aside)} PhotoRec hit(s) set aside: their bytes are "
                    "the wipe's own fill (listed in the report)."
                )

        if not self._quitting:
            if result.erase.ok:
                if not_performed:
                    QMessageBox.warning(self, "Erase complete (verification not performed)", msg_text)
                elif incomplete:
                    QMessageBox.warning(self, "Erase complete (verification incomplete)", msg_text)
                elif triage:
                    QMessageBox.warning(self, "Erase complete (recovery hits need triage)", msg_text)
                else:
                    QMessageBox.information(self, "Erase complete", msg_text)
            elif getattr(result.erase, "cancelled", False):
                QMessageBox.warning(self, "Erase cancelled", f"{result.erase.error}\nReport saved to {base}.pdf")
            else:
                QMessageBox.critical(self, "Erase failed", f"{result.erase.error}\nReport saved to {base}.pdf")

            found = (
                0
                if result.recovery_check is None
                else result.recovery_candidates_found - len(result.recovery_check.set_aside)
            )
            if found > 0 and not triage:
                QMessageBox.warning(self, "Recovery check warning", f"Independent recovery check found {found} recoverable file(s) after the wipe. See the report for details.")

    def _on_failure(self, error: str) -> None:
        self._progress.finish(f"Error: {error}")
        if not self._quitting:
            QMessageBox.critical(self, "Erase failed", error)

    def _on_table_selection_changed(self) -> None:
        info = self._table.selected_device()
        if not info:
            self._firmware_btn.setEnabled(False)
            self._firmware_btn.setToolTip("Select a target first.")
            return

        verdict = classify_target(info, self._backend)
        if not verdict.allowed:
            self._firmware_btn.setEnabled(False)
            self._firmware_btn.setToolTip(f"Not allowed: {verdict.reason}")
            return

        if not (info.is_removable and not info.is_internal):
            self._firmware_btn.setEnabled(False)
            self._firmware_btn.setToolTip("Only available for external/removable drives.")
            return

        if shutil.which("hdparm") is None and shutil.which("nvme") is None:
            self._firmware_btn.setEnabled(False)
            self._firmware_btn.setToolTip("Not available on this OS (missing hdparm/nvme-cli).")
            return

        self._firmware_btn.setEnabled(True)
        self._firmware_btn.setToolTip("Issues real firmware commands (ATA Secure Erase / NVMe Sanitize).")

    def _start_firmware_sanitize(self) -> None:
        info = self._table.selected_device()
        if not info:
            return

        method = "NVMe Sanitize" if getattr(info, "topology_type", "") == "nvme" else "ATA Secure Erase"
        if method == "ATA Secure Erase":
            try:
                if check_security_freeze_lock(info):
                    QMessageBox.warning(
                        self,
                        "Security Freeze Lock active",
                        f"{info.display_name} reports a Security Freeze Lock. Physically unplug and "
                        "reconnect the drive (or suspend/resume this machine), then retry.",
                    )
                    return
            except UnsupportedPlatformError:
                pass
            except Exception as exc:  # noqa: BLE001
                logger.warning("Could not check freeze lock before dialog: %s", exc)

        confirm_token = fingerprint(info)[:8] + "-FIRMWARE"
        warning = (
            f"This issues real firmware commands directly to {info.display_name}'s controller ({method}). "
            f"An interruption, power loss, or unsupported drive can permanently destroy this device. "
            f"This is different from, and riskier than, the standard erase above. It cannot be undone or simulated."
        )
        if not ConfirmDestructiveDialog.confirm(self, warning, confirm_token):
            return

        self._quitting = False
        self._cancel_event = None
        self._progress.start(f"Running {method} on {info.display_name}...")
        
        target_func = execute_nvme_sanitize if method == "NVMe Sanitize" else execute_ata_secure_erase
        self._worker = Worker(
            target_func,
            info=info,
            backend=self._backend,
            ledger=self._ledger,
            user_confirmed=True,
        )
        self._worker.progress.connect(self._on_progress)
        self._worker.succeeded.connect(self._on_firmware_success)
        self._worker.failed.connect(self._on_failure)
        self._worker.start()

    def _on_firmware_success(self, result: FirmwareSanitizeResult) -> None:
        status = "PASS" if result.ok else "FAIL"
        self._progress.finish(f"Firmware Sanitize complete — {status}")
        
        if result.ok:
            QMessageBox.information(self, "Firmware sanitize complete", "PASS: Firmware command completed successfully.")
        else:
            QMessageBox.critical(self, "Firmware sanitize failed", f"FAIL: {result.error}")

