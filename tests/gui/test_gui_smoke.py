"""Headless GUI smoke tests: every page builds, navigation works, and the
safety-relevant UI behaviour (confirm dialog gating, simulation default)
holds after the redesign."""
from PySide6.QtWidgets import QDialogButtonBox

from app.config.settings import SIMULATION_MODE_DEFAULT
from app.gui.widgets.confirm_dialog import ConfirmDestructiveDialog


def test_all_pages_exist_in_sidebar_order(window):
    labels = [b.text().replace("&&", "&") for b in window._nav_group.buttons()]
    assert labels == ["Dashboard", "Drive Eraser", "File & Folder Eraser", "Recovery", "Audit Log", "Reports"]
    assert window._stack.count() == 6
    assert window._stack.currentWidget() is window._dashboard


def test_sidebar_and_dashboard_navigation(window, qtbot):
    window._nav_group.button(3).click()
    assert window._stack.currentWidget() is window._recovery
    window._navigate_to("dashboard")
    window._dashboard.navigate_requested.emit("file_eraser")
    assert window._stack.currentWidget() is window._file_eraser
    assert window._nav_group.checkedButton() is window._nav_group.button(2)


def test_fresh_install_shows_empty_states(window):
    dash = window._dashboard
    assert dash._table.rowCount() == 0
    assert not dash._empty.isHidden()
    assert dash._entries_tile._value.text() == "0"
    assert window._reports._list.count() == 0


def test_dashboard_shows_real_ledger_entries_after_refresh(window, tmp_path):
    ledger = window._ledger
    ledger.append_entry("file_erase", "/tmp/example.txt", {"ok": True})
    window._dashboard.refresh()
    assert window._dashboard._table.rowCount() == 1
    assert window._dashboard._table.item(0, 2).text() == "/tmp/example.txt"
    assert window._dashboard._empty.isHidden()
    assert window._dashboard._chain_tile._value.text() == "Intact"


def test_simulation_mode_starts_checked(window):
    assert SIMULATION_MODE_DEFAULT is True
    assert window._drive_eraser._simulation_checkbox.isChecked()


def test_simulation_note_switches_when_toggled(window):
    view = window._drive_eraser
    view._simulation_checkbox.setChecked(False)
    assert view._simulation_on_note.isHidden() and not view._simulation_off_note.isHidden()
    view._simulation_checkbox.setChecked(True)
    assert not view._simulation_on_note.isHidden() and view._simulation_off_note.isHidden()


def test_confirm_dialog_needs_exact_token_and_acknowledgement(qtbot):
    dialog = ConfirmDestructiveDialog("erase 1 file", "ERASE FILES")
    qtbot.addWidget(dialog)
    ok = dialog._buttons.button(QDialogButtonBox.Ok)
    assert not ok.isEnabled()
    dialog._input.setText("ERASE FILES")
    assert not ok.isEnabled()
    dialog._ack.setChecked(True)
    assert ok.isEnabled()
    dialog._input.setText("erase files")
    assert not ok.isEnabled()


def test_file_queue_badge_and_clear(window):
    view = window._file_eraser
    view._queue_list.addItem("/tmp/a.txt")
    view._queue_list.addItem("/tmp/b.txt")
    assert view._count_badge.text() == "2 files"
    assert view._empty_hint.isHidden()
    view._clear_queue()
    assert view._count_badge.text() == "0 files"
    assert not view._empty_hint.isHidden()


def test_recovery_result_tabs_show_counts(window):
    tabs = window._recovery._results_tabs
    assert tabs.tabText(0) == "Recovered Files  (0)"
    assert tabs.tabText(1).startswith("PII / Metadata Artifacts")


def test_recovery_view_displays_png_gap_carver_candidates(window, tmp_path):
    from app.core.recovery.engine_base import RecoveredFileCandidate

    out = tmp_path / "png_bgc_00001000_00004000.png"
    out.write_bytes(b"\x89PNG\r\n\x1a\n")
    cand = RecoveredFileCandidate(
        source_engine="png_gap_carver",
        recovered_path=str(out),
        suggested_name=out.name,
        size_bytes=8192,
        source_offset=0x1000,
        is_fragmented=True,
        engine_metadata={"gap_carved": True, "header_offset": 0x1000, "footer_offset": 0x4000},
        file_type="PNG",
        sha256="a" * 64,
        confidence_score=60,
    )
    window._recovery._populate_results([cand])
    table = window._recovery._results_table
    assert table.rowCount() == 1
    assert table.item(0, 0).text() == out.name
    assert table.item(0, 1).text() == "png_gap_carver"
    assert table.item(0, 5).text() == "yes"
    assert window._recovery._results_tabs.tabText(0) == "Recovered Files  (1)"


def test_file_dialogs_use_the_themed_qt_dialog_on_every_os(window):
    from PySide6.QtWidgets import QApplication, QFileDialog
    from PySide6.QtCore import Qt
    from app.gui.widgets import file_dialogs

    assert QApplication.testAttribute(Qt.AA_DontUseNativeDialogs)
    dialog = file_dialogs._dialog(window, "Pick", QFileDialog.ExistingFile, "Disk images (*.img);;All files (*)")
    assert dialog.testOption(QFileDialog.DontUseNativeDialog)
    assert isinstance(dialog.iconProvider(), file_dialogs.ThemedIconProvider)
    assert dialog.sidebarUrls(), "sidebar should list home folders and drives"
    assert dialog.nameFilters() == ["Disk images (*.img)", "All files (*)"]
    dialog.close()


def test_badges_are_tall_enough_to_stay_rounded(window):
    from app.gui.widgets import ui

    badge = window._file_eraser._count_badge
    assert badge.height() == ui._BADGE_HEIGHT
    assert ui._BADGE_RADIUS * 2 < ui._BADGE_HEIGHT


def test_pages_scroll_instead_of_overlapping_in_a_short_window(window, qtbot):
    from app.gui.widgets.ui import Page

    window.resize(1000, 560)
    window._navigate_to("file_eraser")
    qtbot.wait(50)
    page = window._file_eraser.findChild(Page)
    assert page.verticalScrollBar().maximum() > 0, "content taller than the window should scroll"
    queue = window._file_eraser._queue_list
    assert queue.height() >= queue.minimumHeight()


def test_gui_window_and_certificate_generation_never_touch_os_keystore(window, qtbot, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QInputDialog, QMessageBox
    from app.core.audit import keystore, ledger as audit_ledger, signing
    from app.core.audit.checkpoint import InMemoryCheckpointStore
    from app.gui import audit_log_view

    calls = []

    def _spy_keystore(name):
        def _blocked(*args, **kwargs):
            calls.append(name)
            raise AssertionError(f"unexpected OS keystore call: {name}")
        return _blocked

    monkeypatch.setattr(keystore, "get_or_create_secret", _spy_keystore("keystore.get_or_create_secret"))
    monkeypatch.setattr(keystore, "put_blob", _spy_keystore("keystore.put_blob"))
    monkeypatch.setattr(keystore, "get_blob", _spy_keystore("keystore.get_blob"))
    monkeypatch.setattr(audit_ledger, "get_or_create_secret", _spy_keystore("ledger.get_or_create_secret"))
    monkeypatch.setattr(signing, "get_or_create_secret", _spy_keystore("signing.get_or_create_secret"))

    assert window._ledger._hermetic is True
    assert isinstance(window._ledger._checkpoints, InMemoryCheckpointStore)

    window._ledger.append_entry("drive_erase", "diskA", {"standard": "single_pass_zero", "result": "PASS"})
    window._dashboard.refresh()
    window._audit_log.refresh()

    cert_out = tmp_path / "gui_cert.json"
    items = iter([("diskA", True)])
    texts = iter([("Op", True), ("Org", True), ("Clear", True)])
    monkeypatch.setattr(QInputDialog, "getItem", staticmethod(lambda *a, **kw: next(items)))
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **kw: next(texts)))
    dialogs = []
    monkeypatch.setattr(audit_log_view.file_dialogs, "save_file", lambda *a, **kw: str(cert_out))
    monkeypatch.setattr(
        QMessageBox,
        "information",
        staticmethod(lambda *a, **kw: dialogs.append(a) or QMessageBox.Ok),
    )

    window._audit_log._generate_certificate()
    worker = window._audit_log._cert_worker
    assert worker is not None
    qtbot.waitUntil(lambda: worker.isFinished() and len(dialogs) == 1, timeout=5000)

    assert cert_out.is_file()
    assert calls == []


def test_gui_generate_certificate_anchors_checkpoint_with_fake_tsa(window, qtbot, tmp_path, monkeypatch):
    import base64
    import json
    from PySide6.QtWidgets import QInputDialog, QMessageBox
    from app.gui import audit_log_view
    from tests.gui.conftest import _make_hermetic_signer

    # Enable a hermetic signer on the GUI ledger so append_entry() creates a signed checkpoint.
    window._ledger._signer = _make_hermetic_signer()
    window._ledger.append_entry("drive_erase", "diskA", {"standard": "nist_800_88_clear", "result": "PASS"})
    window._audit_log.refresh()

    class _FakeTSA:
        def get_timestamp_token(self, data_hash: str) -> dict:
            return {
                "status": "granted",
                "tsa_url": "http://fake-tsa.test/tsr",
                "timestamp": "2026-12-03T00:00:00+00:00",
                "hash": data_hash,
                "rfc3161_der_b64": base64.b64encode(b"fake-granted-tsr").decode("ascii"),
            }

    window._ledger._tsa = _FakeTSA()

    cert_out = tmp_path / "anchored_gui_cert.json"
    items = iter([("diskA", True)])
    texts = iter([("Op", True), ("Org", True), ("Clear - overwrite verified", True)])
    dialogs = []
    monkeypatch.setattr(QInputDialog, "getItem", staticmethod(lambda *a, **kw: next(items)))
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **kw: next(texts)))
    monkeypatch.setattr(audit_log_view.file_dialogs, "save_file", lambda *a, **kw: str(cert_out))
    monkeypatch.setattr(
        QMessageBox,
        "information",
        staticmethod(lambda _parent, title, text: dialogs.append((title, text)) or QMessageBox.Ok),
    )

    window._audit_log._generate_certificate()
    worker = window._audit_log._cert_worker
    assert worker is not None
    qtbot.waitUntil(lambda: worker.isFinished() and len(dialogs) == 1, timeout=5000)

    cert = json.loads(cert_out.read_text(encoding="utf-8"))
    anchor = cert["certificate"]["ledger_checkpoint"]["external_anchor"]
    assert anchor["status"] == "granted"
    assert anchor["tsa_url"] == "http://fake-tsa.test/tsr"
    assert anchor["rfc3161_der_b64"] == base64.b64encode(b"fake-granted-tsr").decode("ascii")
    limitations = " ".join(cert["certificate"]["limitations"])
    assert "external RFC 3161 timestamp token" in limitations
    assert "granted" in dialogs[0][1].lower()


def test_gui_generate_certificate_succeeds_when_tsa_unavailable(window, qtbot, tmp_path, monkeypatch):
    import json
    from PySide6.QtWidgets import QInputDialog, QMessageBox
    from app.gui import audit_log_view
    from tests.gui.conftest import _make_hermetic_signer

    window._ledger._signer = _make_hermetic_signer()
    window._ledger.append_entry("drive_erase", "diskA", {"standard": "nist_800_88_clear", "result": "PASS"})
    window._audit_log.refresh()

    class _UnavailableTSA:
        def get_timestamp_token(self, data_hash: str) -> dict:
            return {
                "status": "unavailable",
                "timestamp": "2026-12-03T00:00:00+00:00",
                "hash": data_hash,
                "rfc3161_der_b64": None,
                "reason": "network unreachable",
            }

    window._ledger._tsa = _UnavailableTSA()

    cert_out = tmp_path / "unanchored_gui_cert.json"
    items = iter([("diskA", True)])
    texts = iter([("Op", True), ("Org", True), ("Clear", True)])
    dialogs = []
    monkeypatch.setattr(QInputDialog, "getItem", staticmethod(lambda *a, **kw: next(items)))
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **kw: next(texts)))
    monkeypatch.setattr(audit_log_view.file_dialogs, "save_file", lambda *a, **kw: str(cert_out))
    monkeypatch.setattr(
        QMessageBox,
        "information",
        staticmethod(lambda _parent, title, text: dialogs.append((title, text)) or QMessageBox.Ok),
    )

    window._audit_log._generate_certificate()
    worker = window._audit_log._cert_worker
    assert worker is not None
    qtbot.waitUntil(lambda: worker.isFinished() and len(dialogs) == 1, timeout=5000)

    cert = json.loads(cert_out.read_text(encoding="utf-8"))
    anchor = cert["certificate"]["ledger_checkpoint"]["external_anchor"]
    assert anchor["status"] == "not_anchored"
    limitations = " ".join(cert["certificate"]["limitations"])
    assert "locally signed only" in limitations
    assert "unavailable" in dialogs[0][1].lower()
    assert "network unreachable" in dialogs[0][1].lower()


def test_audit_log_export_ledger_writes_pdf_and_json_via_worker(window, qtbot, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from app.config.constants import ACTION_REPORT_EXPORT
    from app.gui import audit_log_view

    window._ledger.append_entry("file_erase", "/tmp/sample.txt", {"result": "PASS"})
    window._audit_log.refresh()

    dialogs = []
    monkeypatch.setattr(
        QMessageBox,
        "information",
        staticmethod(lambda _parent, title, text: dialogs.append((title, text)) or QMessageBox.Ok),
    )

    window._audit_log._export_btn.click()
    assert window._audit_log._export_worker is not None
    with qtbot.waitSignal(window._audit_log._export_worker.finished, timeout=5000):
        pass

    pdfs = list(audit_log_view.REPORTS_DIR.glob("audit_ledger_*.pdf"))
    jsons = list(audit_log_view.REPORTS_DIR.glob("audit_ledger_*.json"))
    assert len(pdfs) == 1 and pdfs[0].stat().st_size > 0
    assert len(jsons) == 1 and jsons[0].stat().st_size > 0
    assert window._ledger.get_entries()[-1].action == ACTION_REPORT_EXPORT
    assert len(dialogs) == 1 and "Ledger exported" in dialogs[0][0]


def test_drive_eraser_incomplete_verdict_shows_warning_callout(window, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from app.core.devices.enumerator import disk_image_info
    from app.core.erasure.drive_eraser import DriveEraseResult
    from app.core.erasure.post_erase_verification import VerifiedDriveEraseResult
    from app.core.recovery.scan_service import EngineRun, ScanSummary
    from app.core.reporting.report_builder import build_drive_erase_report

    img = tmp_path / "fake.img"
    img.write_bytes(b"\x00" * 4096)
    info = disk_image_info(str(img))

    warnings = []
    monkeypatch.setattr(
        QMessageBox,
        "warning",
        staticmethod(lambda _parent, title, text: warnings.append((title, text)) or QMessageBox.Ok),
    )

    erase_res = DriveEraseResult(
        ok=True,
        device_fingerprint="fp",
        standard_id="single_pass_zero",
        simulation_mode=False,
        effective_target_path=str(img),
    )
    scan_summary = ScanSummary(
        source_path=str(img),
        candidates=[],
        engines_used=["pytsk3"],
        engines_unavailable=[],
        engine_runs=[EngineRun("pytsk3", "ran", 0), EngineRun("photorec", "crashed", 0, "timeout")],
    )
    verified = VerifiedDriveEraseResult(
        erase=erase_res,
        recovery_check=scan_summary,
        recovery_candidates_found=0,
        check_performed=True,
        verdict="incomplete",
    )

    window._drive_eraser._on_success(verified, info)
    callout = window._drive_eraser._verification_callout
    assert not callout.isHidden()
    assert callout.objectName() == "Callout"
    assert "photorec" in callout.label.text()
    assert len(warnings) == 1 and "incomplete" in warnings[0][0].lower()

    report = build_drive_erase_report(erase_res, info, scan_summary)
    assert report.summary["post_erase_verification"]["verdict"] == "incomplete"
    assert "INCOMPLETE" in (report.notice or "")

    unavail_summary = ScanSummary(
        source_path=str(img),
        candidates=[],
        engines_used=["pytsk3"],
        engines_unavailable=["photorec"],
        engine_runs=[EngineRun("pytsk3", "ran", 0), EngineRun("photorec", "unavailable", 0)],
    )
    unavail_verified = VerifiedDriveEraseResult(
        erase=erase_res,
        recovery_check=unavail_summary,
        recovery_candidates_found=0,
        check_performed=True,
        verdict="incomplete",
    )
    window._drive_eraser._on_success(unavail_verified, info)
    assert "photorec not installed" in callout.label.text()
    assert "photorec not installed" in warnings[-1][1]


def test_close_event_with_running_fake_erase_sets_cancel_event(window, monkeypatch):
    import threading
    from PySide6.QtGui import QCloseEvent
    from PySide6.QtWidgets import QMessageBox

    cancel_event = threading.Event()

    class _FakeWorker:
        def __init__(self):
            self.running = True

        def isRunning(self) -> bool:
            return self.running

        def wait(self, _ms: int = 0) -> bool:
            self.running = False
            return True

    fake_worker = _FakeWorker()
    window._drive_eraser._worker = fake_worker
    window._drive_eraser._cancel_event = cancel_event

    prompts: list[tuple[str, str]] = []
    monkeypatch.setattr(
        QMessageBox,
        "question",
        staticmethod(lambda _parent, title, text, *_args: prompts.append((title, text)) or QMessageBox.No),
    )

    no_event = QCloseEvent()
    window.closeEvent(no_event)
    assert not no_event.isAccepted()
    assert not cancel_event.is_set()
    assert fake_worker.running is True

    monkeypatch.setattr(
        QMessageBox,
        "question",
        staticmethod(lambda _parent, title, text, *_args: prompts.append((title, text)) or QMessageBox.Yes),
    )

    yes_event = QCloseEvent()
    window.closeEvent(yes_event)
    assert yes_event.isAccepted()
    assert cancel_event.is_set()
    assert fake_worker.running is False
    assert "Stopping…" in window._drive_eraser._progress._log.toPlainText()
    assert any(
        "An erase is running. Stop it and quit? The drive will be left partially erased." in text
        for _title, text in prompts
    )


def test_light_theme_builds_stylesheet_when_app_theme_is_light(qapp, monkeypatch):
    from app.gui import theme

    monkeypatch.setenv("APP_THEME", "light")
    stylesheet = theme.build_stylesheet()
    assert theme.active_theme() == "light"
    assert theme.COLORS["bg"] == theme._LIGHT_COLORS["bg"]
    assert theme.COLORS["bg"] in stylesheet
    assert theme.TONE_COLORS["success"][0] == theme._LIGHT_COLORS["success"]
    theme.apply_theme(qapp)

    monkeypatch.delenv("APP_THEME", raising=False)
    theme.apply_theme(qapp)
    assert theme.active_theme() == "dark"
    assert theme.COLORS["bg"] == theme._DARK_COLORS["bg"]
