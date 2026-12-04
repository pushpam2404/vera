"""Entry point: launches the QApplication and MainWindow."""
from __future__ import annotations

import signal
import sys
import threading

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from app.gui.main_window import MainWindow
from app.gui.theme import apply_theme
from app.utils.logging_setup import setup_logging


def _set_windows_app_id() -> None:
    """Gives the app its own taskbar identity on Windows (otherwise it groups
    under python.exe with Python's icon)."""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("VERA.App")
    except Exception:  # noqa: BLE001 - cosmetic only
        pass


def migrate_legacy_state() -> None:
    """Migrate legacy data directory and keystore items to VERA before opening the ledger."""
    from app.config import settings
    from app.core.audit.keystore import migrate_legacy_keystore

    settings.migrate_legacy_data_dir()
    old_base = settings.legacy_base_dir()
    old_data_dir = (old_base / "data") if old_base is not None else None
    migrate_legacy_keystore(old_data_dir=old_data_dir, new_data_dir=settings.DATA_DIR)


def _self_check() -> int:
    """`--self-check`: used by CI on the packaged build. Reports which optional
    forensics libraries load inside this build, builds the main window
    offscreen (catches missing fonts/icons/Qt plugins), then exits.
    Exit code 1 only if the window itself can't be built."""
    import importlib
    import os

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    # A windowed build (console=False) has no stdout on Windows, so CI passes
    # VERA_SELFCHECK_OUT and reads the results from that file instead.
    out_path = os.environ.get("VERA_SELFCHECK_OUT")
    out = open(out_path, "w", encoding="utf-8") if out_path else sys.stdout

    def print(line: str) -> None:  # noqa: A001 - local shadow, self-check only
        out.write(line + "\n")
        out.flush()

    for name in ("pytsk3", "magika", "ppdeep", "magic", "cryptography", "keyring"):
        try:
            importlib.import_module(name)
            print(f"SELF-CHECK {name}: loaded")
        except Exception as exc:  # noqa: BLE001 - optional deps may be absent by design
            print(f"SELF-CHECK {name}: NOT loaded ({type(exc).__name__}: {exc})")
    try:
        from app.config.settings import DATA_DIR

        if "APP_DATA_DIR" not in os.environ:
            migrate_legacy_state()
        app = QApplication(sys.argv[:1])
        apply_theme(app)
        MainWindow()
        print(f"SELF-CHECK window: built OK; data dir {DATA_DIR}")
        return 0
    except Exception as exc:  # noqa: BLE001
        print(f"SELF-CHECK window: FAILED ({type(exc).__name__}: {exc})")
        return 1


def _install_signal_handlers(app: QApplication, window: MainWindow | None = None) -> QTimer:
    """Install SIGINT/SIGTERM handlers that cancel any running drive erase and
    quit the Qt loop cleanly, plus a 500 ms timer so the Python interpreter wakes
    up to run them."""
    if threading.current_thread() is threading.main_thread():
        shutting_down = False

        def _shutdown() -> None:
            nonlocal shutting_down
            if shutting_down:
                return
            shutting_down = True
            if window is not None:
                window._quitting_via_signal = True
                if window._drive_eraser.erase_running():
                    window._drive_eraser.request_cancel(quitting=True)
                    window._drive_eraser.wait_for_worker(timeout_s=60.0)
            app.quit()

        def _handle_signal(_signum, _frame) -> None:
            QTimer.singleShot(0, _shutdown)

        for sig_name in ("SIGINT", "SIGTERM"):
            sig = getattr(signal, sig_name, None)
            if sig is not None:
                signal.signal(sig, _handle_signal)

    timer = QTimer(app)
    timer.setInterval(500)
    timer.timeout.connect(lambda: None)
    timer.start()
    return timer


def main() -> int:
    if "--self-check" in sys.argv:
        return _self_check()
    setup_logging()
    _set_windows_app_id()
    migrate_legacy_state()
    app = QApplication(sys.argv)
    app.setApplicationName("VERA")
    apply_theme(app)
    window = MainWindow()
    _signal_timer = _install_signal_handlers(app, window)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
