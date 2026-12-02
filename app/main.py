"""Entry point: launches the QApplication and MainWindow."""
from __future__ import annotations

import sys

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

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("SIH149.SecureEraseRecovery")
    except Exception:  # noqa: BLE001 - cosmetic only
        pass


def _self_check() -> int:
    """`--self-check`: used by CI on the packaged build. Reports which optional
    forensics libraries load inside this build, builds the main window
    offscreen (catches missing fonts/icons/Qt plugins), then exits.
    Exit code 1 only if the window itself can't be built."""
    import importlib
    import os

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    # A windowed build (console=False) has no stdout on Windows, so CI passes
    # SIH149_SELFCHECK_OUT and reads the results from that file instead.
    out_path = os.environ.get("SIH149_SELFCHECK_OUT")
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

        app = QApplication(sys.argv[:1])
        apply_theme(app)
        MainWindow()
        print(f"SELF-CHECK window: built OK; data dir {DATA_DIR}")
        return 0
    except Exception as exc:  # noqa: BLE001
        print(f"SELF-CHECK window: FAILED ({type(exc).__name__}: {exc})")
        return 1


def main() -> int:
    if "--self-check" in sys.argv:
        return _self_check()
    setup_logging()
    _set_windows_app_id()
    app = QApplication(sys.argv)
    app.setApplicationName("Integrated Secure Erasure & Recovery Tool")
    apply_theme(app)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
