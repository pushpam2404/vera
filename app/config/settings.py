"""App-wide runtime configuration.

Paths default to a `data/` directory under the project root so the audit
ledger, generated reports, and demo images stay out of the source tree
(see .gitignore). Override via environment variables for testing.
"""
from __future__ import annotations

import logging
import os
import shutil
import stat
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
LEGACY_APP_DIR_NAME = "SIH149-SecureEraseRecovery"
APP_DIR_NAME = "VERA"

_logger = logging.getLogger(__name__)


def _platform_app_data_root() -> Path:
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")


def legacy_base_dir() -> Path | None:
    """Previous SIH149 app-data folder when running as a frozen bundle, else None."""
    if not getattr(sys, "frozen", False):
        return None
    return _platform_app_data_root() / LEGACY_APP_DIR_NAME


def _default_base_dir() -> Path:
    """Running from source: the project root (as before). Running as a
    PyInstaller bundle: the per-user app-data folder, because the bundle's
    own directory is a temporary extraction folder that is deleted on exit."""
    if not getattr(sys, "frozen", False):
        return PROJECT_ROOT
    return _platform_app_data_root() / APP_DIR_NAME


def _enforce_private_permissions(root: Path) -> None:
    """Best-effort 0600 on migrated key/blob fallback files."""
    for pattern in ("*.key", "*.blob"):
        for path in root.rglob(pattern):
            try:
                os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
            except OSError:
                pass


def migrate_legacy_data_dir(
    old_base: Path | None = None,
    new_base: Path | None = None,
) -> bool:
    """Copy the legacy app-data directory to the VERA location once if missing.

    Never moves or deletes the legacy directory. Returns True if copied.
    """
    src = old_base if old_base is not None else legacy_base_dir()
    dst = new_base if new_base is not None else BASE_DIR
    if src is None or src == dst:
        return False
    if dst.exists() or not src.exists():
        return False
    shutil.copytree(src, dst)
    _enforce_private_permissions(dst)
    _logger.info("Migrated legacy data directory from '%s' to '%s' (legacy copy kept)", src, dst)
    return True


BASE_DIR = _default_base_dir()
DATA_DIR = Path(os.environ.get("APP_DATA_DIR", BASE_DIR / "data"))
REPORTS_DIR = Path(os.environ.get("APP_REPORTS_DIR", BASE_DIR / "reports"))
AUDIT_DB_PATH = Path(os.environ.get("APP_AUDIT_DB", DATA_DIR / "audit_ledger.sqlite3"))

# When true, drive-erase operations are redirected to a scratch copy of the
# selected disk image instead of writing to the real target. Always safe to
# leave on for demos; must be explicitly disabled to touch a real device.
SIMULATION_MODE_DEFAULT = True

LOG_LEVEL = os.environ.get("APP_LOG_LEVEL", "INFO")

def _bundled_root() -> Path:
    """Base path for bundled read-only assets (repo root from source, _MEIPASS when frozen)."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return PROJECT_ROOT


DEFAULT_TSA_URL = "http://timestamp.digicert.com"
DEFAULT_TSA_CA_FILE = _bundled_root() / "app" / "config" / "tsa" / "digicert_tsa_ca.pem"

# RFC 3161 Time-Stamping Authority configuration. Enabled by default against
# DigiCert's public TSA with the bundled DigiCert Trusted Root G4 PEM.
# Override via APP_TSA_URL / APP_TSA_CA_FILE, or set APP_TSA_URL="" to disable.
TSA_URL = os.environ.get("APP_TSA_URL", DEFAULT_TSA_URL)
TSA_CA_FILE = os.environ.get("APP_TSA_CA_FILE", str(DEFAULT_TSA_CA_FILE))


def ensure_data_dirs() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
