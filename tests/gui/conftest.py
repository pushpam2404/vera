"""GUI tests run headless: the offscreen Qt platform needs no display, so
they work on CI runners (Windows, Linux, macOS) and over SSH."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

from app.core.audit import keystore, ledger as audit_ledger, signing  # noqa: E402
from app.core.audit.certificate import CertificateGenerator  # noqa: E402
from app.gui import audit_log_view, dashboard_view, drive_eraser_view, main_window, recovery_view, report_view  # noqa: E402
from app.gui.theme import apply_theme  # noqa: E402

_GUI_TEST_HMAC_KEY = b"gui-test-only-fixed-key-not-for-production"
_GUI_TEST_SIGNING_SEED = b"\x05" * 32


def _make_hermetic_signer() -> signing.CertificateSigner:
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(signing, "get_or_create_secret", lambda key_name, nbytes=32: _GUI_TEST_SIGNING_SEED)
        mp.setattr(signing, "used_keystore", lambda: False)
        return signing.CertificateSigner()


@pytest.fixture()
def window(qtbot, qapp, tmp_path, monkeypatch):
    """MainWindow wired to a throwaway audit DB and reports folder, with device
    enumeration and OS keystore access stubbed out so tests stay hermetic."""
    reports = tmp_path / "reports"
    reports.mkdir()
    hermetic_signer = _make_hermetic_signer()
    real_ledger_cls = audit_ledger.AuditLedger

    def _hermetic_ledger(db_path, hmac_key=None, **kwargs):
        if hmac_key is None:
            hmac_key = _GUI_TEST_HMAC_KEY
        return real_ledger_cls(db_path, hmac_key=hmac_key, **kwargs)

    def _hermetic_cert_generator(ledger_arg, operator_name, org_name, signer=None):
        return CertificateGenerator(
            ledger_arg,
            operator_name,
            org_name,
            signer=signer if signer is not None else hermetic_signer,
        )

    def _fail_keystore(*args, **kwargs):
        raise AssertionError("GUI tests must never touch the OS keystore")

    monkeypatch.setattr(keystore, "get_or_create_secret", _fail_keystore)
    monkeypatch.setattr(keystore, "put_blob", _fail_keystore)
    monkeypatch.setattr(keystore, "get_blob", _fail_keystore)
    monkeypatch.setattr(audit_ledger, "get_or_create_secret", _fail_keystore)
    monkeypatch.setattr(signing, "get_or_create_secret", _fail_keystore)

    monkeypatch.setattr(main_window, "AUDIT_DB_PATH", tmp_path / "audit.sqlite3")
    monkeypatch.setattr(main_window, "ensure_data_dirs", lambda: None)
    monkeypatch.setattr(main_window, "AuditLedger", _hermetic_ledger)
    monkeypatch.setattr(audit_log_view, "CertificateGenerator", _hermetic_cert_generator)
    monkeypatch.setattr(audit_log_view, "REPORTS_DIR", reports)
    monkeypatch.setattr(dashboard_view, "REPORTS_DIR", reports)
    monkeypatch.setattr(report_view, "REPORTS_DIR", reports)
    monkeypatch.setattr(drive_eraser_view, "list_devices", lambda: [])
    monkeypatch.setattr(recovery_view, "list_devices", lambda: [])
    apply_theme(qapp)
    win = main_window.MainWindow()
    qtbot.addWidget(win)
    win.show()
    yield win
    win.close()
