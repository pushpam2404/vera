"""Firmware-level sanitize (NIST 800-88 Purge): ATA Secure Erase and NVMe Sanitize.

Two layers live here:

* generate_*_command / simulate_firmware_sanitize only build the command
  strings and log them. They run nothing.
* execute_ata_secure_erase / execute_nvme_sanitize really run hdparm / nvme-cli.
  They need explicit confirmation, refuse anything that is not an
  external/removable drive, unmount volumes first, and only work where those
  tools exist (Linux).

These commands can leave a drive locked (ATA password set, erase failed) or
unusable if power is lost mid-way. The execute_* path has not been run
against physical hardware, only against mocked subprocess calls in the tests.
"""
from __future__ import annotations

import json
import platform
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from typing import Callable

from app.config.constants import ACTION_FIRMWARE_SANITIZE, CHUNK_SIZE
from app.core.audit.ledger import AuditLedger
from app.core.devices.backend_base import DeviceBackend, DeviceInfo
from app.core.devices.fingerprint import fingerprint
from app.core.devices.safety import assert_safe
from app.core.erasure.drive_eraser import ConfirmationRequiredError
from app.core.erasure.verifier import _sample_offsets
from app.utils.entropy import is_constant_fill, shannon_entropy
from app.utils.logging_setup import get_logger

logger = get_logger(__name__)


def generate_nvme_format_command(info: DeviceInfo) -> list[str]:
    """Generates the NVMe Format NVM command (IEEE 2883-2022 Purge/Sanitize).

    This command instructs the NVMe controller to securely erase all namespaces.
    """
    if "nvme" not in info.path:
        raise ValueError(f"Drive {info.path} is not an NVMe device.")

    return ["nvme", "format", info.path, "--ses=1"]


def generate_hdparm_security_erase_command(info: DeviceInfo, password: str = "NULL") -> list[str]:
    """Generates the ATA Secure Erase command via hdparm."""
    return ["hdparm", "--user-master", "u", "--security-erase", password, info.path]


def simulate_firmware_sanitize(info: DeviceInfo, method: str) -> dict:
    """Simulates a firmware sanitize and returns the audit trail data."""
    if method == "nvme_format":
        cmd = generate_nvme_format_command(info)
    elif method == "ata_secure_erase":
        cmd = generate_hdparm_security_erase_command(info)
    else:
        raise ValueError(f"Unknown firmware sanitize method: {method}")

    logger.info("SIMULATED FIRMWARE SANITIZE: %s", " ".join(cmd))

    return {
        "command": " ".join(cmd),
        "status": "simulated",
        "compliance": "none - command was generated but NOT executed; no Purge performed",
        "message": "For safety, firmware commands are logged but not executed.",
    }


class UnsupportedPlatformError(RuntimeError):
    """Raised when the current OS/toolchain can't perform this firmware operation."""


class NonExternalTargetError(RuntimeError):
    """Raised when the target is not confirmed external/removable — firmware
    commands are only ever allowed against external/removable drives."""


class SecurityFreezeLockError(RuntimeError):
    """Raised when the drive reports a Security Freeze Lock — this cannot be
    cleared by software; the operator must physically unplug/replug the
    drive (or suspend/resume the host) and try again."""


@dataclass
class FirmwareSanitizeResult:
    ok: bool
    method: str  # "ata_secure_erase" | "nvme_sanitize"
    command: list[str]
    exit_code: int | None
    device_fingerprint: str
    error: str | None = None
    prepare_actions: list[str] = field(default_factory=list)
    sanitize_log: dict | None = None
    post_sanitize_readback: dict | None = None
    elapsed_seconds: float | None = None


def _assert_safe_for_firmware(info: DeviceInfo, backend: DeviceBackend) -> None:
    assert_safe(info, backend)
    if not (info.is_removable and not info.is_internal):
        raise NonExternalTargetError(
            f"Firmware sanitize refused: {info.display_name} is not confirmed external/removable. "
            "This operation is only permitted on external/removable drives."
        )


def _prepare_raw_actions(info: DeviceInfo, backend: DeviceBackend) -> list[str]:
    if info.is_disk_image:
        return []
    actions = backend.prepare_for_raw_write(info)
    return list(actions) if isinstance(actions, (list, tuple)) else []


def check_security_freeze_lock(info: DeviceInfo) -> bool:
    """Returns True if hdparm -I reports the drive as frozen. Linux only."""
    if platform.system() != "Linux" or shutil.which("hdparm") is None:
        raise UnsupportedPlatformError("hdparm is required and only available on Linux.")
    proc = subprocess.run(["hdparm", "-I", info.path], capture_output=True, text=True, timeout=30)
    output = proc.stdout.lower()
    if "not\tfrozen" in output or "not frozen" in output:
        return False
    if "frozen" in output:
        return True
    logger.warning("Could not determine freeze-lock state for %s; treating as frozen (refusing).", info.path)
    return True


def _verify_ata_post_erase_state(info: DeviceInfo) -> dict:
    """Re-read `hdparm -I` after ATA Secure Erase to confirm security is no longer enabled."""
    proc = subprocess.run(["hdparm", "-I", info.path], capture_output=True, text=True, timeout=30)
    output = (proc.stdout or "").lower()
    if proc.returncode != 0:
        return {"security_state": "unknown", "verified": False, "detail": proc.stderr.strip()}
    if "not\tenabled" in output or "not enabled" in output:
        return {"security_state": "not_enabled", "verified": True}
    if "enabled" in output:
        return {"security_state": "still_enabled", "verified": False}
    return {"security_state": "unconfirmed", "verified": True}


def _parse_nvme_sstat(value) -> str:
    if isinstance(value, int):
        code = value & 0x7
        return {
            1: "completed",
            2: "in_progress",
            3: "failed",
            4: "completed",
        }.get(code, "unknown")
    if isinstance(value, str):
        low = value.lower()
        if "completed" in low or "success" in low:
            return "completed"
        if "in progress" in low or "in_progress" in low:
            return "in_progress"
        if "fail" in low:
            return "failed"
    return "unknown"


def read_sanitize_log(info: DeviceInfo) -> dict:
    """Query `nvme sanitize-log -o json <dev>` and parse status defensively."""
    log_cmd = ["nvme", "sanitize-log", "-o", "json", info.path]
    proc = subprocess.run(log_cmd, capture_output=True, text=True, timeout=30)
    stdout = proc.stdout or ""
    if proc.returncode != 0:
        return {
            "status": "unknown",
            "sprog": None,
            "error": (proc.stderr or "").strip() or f"exit code {proc.returncode}",
        }

    # Prefer structured JSON output across nvme-cli versions.
    try:
        parsed = json.loads(stdout)
        if isinstance(parsed, dict):
            # Some nvme-cli builds nest fields under a single device key.
            payload = parsed
            if "sstat" not in payload and len(payload) == 1:
                only_val = next(iter(payload.values()))
                if isinstance(only_val, dict):
                    payload = only_val
            sstat = payload.get("sstat", payload.get("sanitize_status"))
            sprog = payload.get("sprog", payload.get("sanitize_progress"))
            status = _parse_nvme_sstat(sstat)
            return {"status": status, "sprog": sprog, "sstat": sstat}
    except (json.JSONDecodeError, TypeError, ValueError):
        pass

    # Explicit legacy plain-text fallback for older nvme-cli or mocked text.
    low = stdout.lower()
    if "sanitize completed successfully" in low:
        return {"status": "completed", "sprog": None}
    if "sanitize in progress" in low:
        return {"status": "in_progress", "sprog": None}
    if "sanitize failed" in low:
        return {"status": "failed", "sprog": None}
    return {"status": "unknown", "sprog": None}


def _verify_post_sanitize_readback(
    info: DeviceInfo,
    backend: DeviceBackend,
    *,
    verify_fraction: float | None = None,
) -> dict:
    """Read back addressable LBAs after firmware Purge to detect drives that
    report success while still returning readable non-uniform data."""
    if info.size_bytes <= 0:
        return {"performed": False, "reason": "zero-size target"}
    offsets = _sample_offsets(info.size_bytes, CHUNK_SIZE, fraction=verify_fraction)
    entropies: list[float] = []
    all_zero = True
    all_ones = True
    failures: list[int] = []
    try:
        with backend.open_raw(info, "rb") as f:
            for offset in offsets:
                f.seek(offset)
                length = min(CHUNK_SIZE, info.size_bytes - offset)
                data = f.read(length)
                if not isinstance(data, (bytes, bytearray)) or len(data) != length:
                    return {"performed": False, "reason": "raw read unavailable or short"}
                raw = bytes(data)
                entropies.append(shannon_entropy(raw))
                if not is_constant_fill(raw, 0x00):
                    all_zero = False
                if not is_constant_fill(raw, 0xFF):
                    all_ones = False
                if not (is_constant_fill(raw, 0x00) or is_constant_fill(raw, 0xFF)):
                    failures.append(offset)
    except OSError as exc:
        return {"performed": False, "reason": str(exc)}

    return {
        "performed": True,
        "samples_checked": len(offsets),
        "offsets_checked": offsets,
        "all_zero": all_zero,
        "all_ones": all_ones,
        "constant_fill_ok": all_zero or all_ones,
        "mean_entropy": (sum(entropies) / len(entropies)) if entropies else 0.0,
        "non_constant_offsets": failures,
    }


def execute_ata_secure_erase(
    info: DeviceInfo,
    backend: DeviceBackend,
    ledger: AuditLedger,
    *,
    user_confirmed: bool,
    password: str = "NULL",
    progress_cb: Callable[[str], None] | None = None,
    verify_fraction: float | None = None,
) -> FirmwareSanitizeResult:
    if not user_confirmed:
        raise ConfirmationRequiredError("Firmware sanitize requires explicit user confirmation.")
    _assert_safe_for_firmware(info, backend)
    if platform.system() != "Linux" or shutil.which("hdparm") is None:
        raise UnsupportedPlatformError("ATA Secure Erase requires hdparm, which is only available on Linux.")
    if check_security_freeze_lock(info):
        raise SecurityFreezeLockError(
            f"{info.display_name} reports a Security Freeze Lock. Physically unplug and "
            "reconnect the drive (or suspend/resume this machine), then retry."
        )

    prepare_actions = _prepare_raw_actions(info, backend)
    dev_fingerprint = fingerprint(info)
    set_pass_cmd = ["hdparm", "--user-master", "u", "--security-set-pass", password, info.path]
    erase_cmd = ["hdparm", "--user-master", "u", "--security-erase", password, info.path]

    if progress_cb:
        progress_cb("Setting ATA security password...")
    set_pass_proc = subprocess.run(set_pass_cmd, capture_output=True, text=True, timeout=30)
    if set_pass_proc.returncode != 0:
        result = FirmwareSanitizeResult(
            ok=False,
            method="ata_secure_erase",
            command=set_pass_cmd,
            exit_code=set_pass_proc.returncode,
            device_fingerprint=dev_fingerprint,
            error=f"security-set-pass failed: {set_pass_proc.stderr.strip()}",
            prepare_actions=prepare_actions,
        )
        _log_firmware_result(ledger, info, dev_fingerprint, result)
        return result

    if progress_cb:
        progress_cb("Issuing ATA SECURITY ERASE UNIT command...")
    started = time.monotonic()
    erase_proc = subprocess.run(erase_cmd, capture_output=True, text=True, timeout=3600)
    elapsed = round(time.monotonic() - started, 3)

    ok = erase_proc.returncode == 0
    error = None if ok else erase_proc.stderr.strip()
    ata_check: dict | None = None
    readback: dict | None = None

    if ok:
        ata_check = _verify_ata_post_erase_state(info)
        if not ata_check.get("verified", False):
            ok = False
            error = f"ATA post-erase verification failed: {ata_check.get('security_state')}"
        else:
            if progress_cb:
                progress_cb("Running post-sanitize read-back verification...")
            readback = _verify_post_sanitize_readback(info, backend, verify_fraction=verify_fraction)

    result = FirmwareSanitizeResult(
        ok=ok,
        method="ata_secure_erase",
        command=erase_cmd,
        exit_code=erase_proc.returncode,
        device_fingerprint=dev_fingerprint,
        error=error,
        prepare_actions=prepare_actions,
        sanitize_log=ata_check,
        post_sanitize_readback=readback,
        elapsed_seconds=elapsed,
    )
    _log_firmware_result(ledger, info, dev_fingerprint, result)
    return result


def execute_nvme_sanitize(
    info: DeviceInfo,
    backend: DeviceBackend,
    ledger: AuditLedger,
    *,
    user_confirmed: bool,
    sanact: str = "0x02",
    poll_interval_s: float = 5.0,
    max_polls: int = 240,  # 20 minutes at 5s intervals — Sanitize can be slow
    progress_cb: Callable[[str], None] | None = None,
    verify_fraction: float | None = None,
) -> FirmwareSanitizeResult:
    if not user_confirmed:
        raise ConfirmationRequiredError("Firmware sanitize requires explicit user confirmation.")
    _assert_safe_for_firmware(info, backend)
    if shutil.which("nvme") is None:
        raise UnsupportedPlatformError("NVMe Sanitize requires the nvme-cli tool, which is not installed.")

    prepare_actions = _prepare_raw_actions(info, backend)
    dev_fingerprint = fingerprint(info)
    cmd = ["nvme", "sanitize", info.path, f"--sanact={sanact}"]
    started = time.monotonic()
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    if proc.returncode != 0:
        result = FirmwareSanitizeResult(
            ok=False,
            method="nvme_sanitize",
            command=cmd,
            exit_code=proc.returncode,
            device_fingerprint=dev_fingerprint,
            error=proc.stderr.strip(),
            prepare_actions=prepare_actions,
        )
        _log_firmware_result(ledger, info, dev_fingerprint, result)
        return result

    for _ in range(max_polls):
        time.sleep(poll_interval_s)
        log_state = read_sanitize_log(info)
        status = log_state.get("status", "unknown")
        if progress_cb:
            progress_cb(f"NVMe sanitize status: {status} (progress={log_state.get('sprog')})")
        if status == "completed":
            elapsed = round(time.monotonic() - started, 3)
            readback = _verify_post_sanitize_readback(info, backend, verify_fraction=verify_fraction)
            result = FirmwareSanitizeResult(
                ok=True,
                method="nvme_sanitize",
                command=cmd,
                exit_code=0,
                device_fingerprint=dev_fingerprint,
                error=None,
                prepare_actions=prepare_actions,
                sanitize_log=log_state,
                post_sanitize_readback=readback,
                elapsed_seconds=elapsed,
            )
            _log_firmware_result(ledger, info, dev_fingerprint, result)
            return result
        if status == "failed":
            result = FirmwareSanitizeResult(
                ok=False,
                method="nvme_sanitize",
                command=cmd,
                exit_code=None,
                device_fingerprint=dev_fingerprint,
                error="Device reported sanitize failure.",
                prepare_actions=prepare_actions,
                sanitize_log=log_state,
            )
            _log_firmware_result(ledger, info, dev_fingerprint, result)
            return result
        if status == "unknown":
            result = FirmwareSanitizeResult(
                ok=False,
                method="nvme_sanitize",
                command=cmd,
                exit_code=None,
                device_fingerprint=dev_fingerprint,
                error="Sanitize completion could not be confirmed (sanitize-log status unknown).",
                prepare_actions=prepare_actions,
                sanitize_log=log_state,
            )
            _log_firmware_result(ledger, info, dev_fingerprint, result)
            return result

    result = FirmwareSanitizeResult(
        ok=False,
        method="nvme_sanitize",
        command=cmd,
        exit_code=None,
        device_fingerprint=dev_fingerprint,
        error=f"Timed out waiting for sanitize completion after {max_polls * poll_interval_s:.0f}s.",
        prepare_actions=prepare_actions,
    )
    _log_firmware_result(ledger, info, dev_fingerprint, result)
    return result


def _log_firmware_result(ledger: AuditLedger, info: DeviceInfo, dev_fingerprint: str, result: FirmwareSanitizeResult) -> None:
    ledger.append_entry(
        action=ACTION_FIRMWARE_SANITIZE,
        target=f"{info.display_name} ({dev_fingerprint})",
        payload={
            "method": result.method,
            "command": result.command,
            "exit_code": result.exit_code,
            "result": "PASS" if result.ok else "FAIL",
            "error": result.error,
            "prepare_actions": result.prepare_actions,
            "sanitize_log": result.sanitize_log,
            "post_sanitize_readback": result.post_sanitize_readback,
            "elapsed_seconds": result.elapsed_seconds,
        },
    )
