"""External-wiper baseline: dc3dd vs VERA zero-fill erase + full verification.

Compares ``dc3dd`` (``hwipe=`` with ``hash=sha256``) against VERA's
``run_drive_erase()`` (single-pass zero / NIST 800-88 Clear with
``verify_fraction=1.0``, ``constant`` mode) across synthetic random-filled disk
images (default: 16 MiB, 512 MiB, 2 GiB) attached via ``hdiutil``.

Usage:
    .venv/bin/python -m scripts.experiments.dc3dd_baseline
    .venv/bin/python -m scripts.experiments.dc3dd_baseline --sizes 16M --warmup 0 --repeats 2
"""
from __future__ import annotations

DC3DD_BUFSZ = 4 * 1024 * 1024  # match VERA CHUNK_SIZE so both use 4 MiB I/O
import argparse
import contextlib
import json
import os
import platform
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

from app.config.constants import (
    CHUNK_SIZE,
    STANDARD_NIST_800_88_CLEAR,
    STANDARD_SINGLE_PASS_ZERO,
)
from app.core.audit.ledger import AuditLedger
from app.core.devices.backend_base import DeviceBackend, DeviceInfo
from app.core.devices.enumerator import disk_image_info, get_backend
from app.core.devices.safety import classify_target
from app.core.erasure.drive_eraser import run_drive_erase
from scripts.experiments.compare_verification import _format_size_label, parse_size_arg

_HERMETIC_KEY = b"dc3dd-baseline-hermetic-key"
DEFAULT_OUT_DIR = Path("study/dc3dd_baseline")
DEFAULT_WARMUP = 1
DEFAULT_REPEATS = 5
DEFAULT_SIZES = (
    16 * 1024 * 1024,
    512 * 1024 * 1024,
    2 * 1024 * 1024 * 1024,
)
DEFAULT_DC3DD_BIN = "/opt/homebrew/bin/dc3dd"

_FLOAT_RE = r"[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?"
_COPIED_RE = re.compile(rf"^\s*(\d+)\s+bytes\s+\([^)]+\)\s+copied\s+\(\s*100%\s*\),\s*({_FLOAT_RE})\s*s", re.M)
_HASHED_RE = re.compile(rf"^\s*(\d+)\s+bytes\s+\([^)]+\)\s+hashed\s+\(\s*100%\s*\),\s*({_FLOAT_RE})\s*s", re.M)
_INPUT_SECTORS_RE = re.compile(r"input results for pattern `[^']+':\s*\n\s*(\d+)\s+sectors in", re.M)
_INPUT_HASH_RE = re.compile(r"input results for pattern `[^']+':.*?\n\s*\d+\s+sectors in\s*\n\s*([0-9a-fA-F]{64})\s+\(sha256\)", re.M | re.S)
_OUTPUT_RE = re.compile(
    r"output results for device `[^']+':\s*\n\s*(\d+)\s+sectors out\s*\n\s*\[([^\]]+)\]\s+([0-9a-fA-F]{64})\s+\(sha256\)",
    re.M,
)


class _TimingFileProxy:
    """Wraps the raw file object yielded by open_raw() to capture sub-0.1s phase timings."""

    def __init__(self, inner) -> None:
        self._inner = inner
        self.wrote_bytes = 0
        self.read_bytes = 0
        self.t_open = time.perf_counter()
        self.t_write_end: float | None = None
        self.t_verify_start: float | None = None
        self.t_verify_end: float | None = None

    def write(self, data):
        n = self._inner.write(data)
        if n:
            self.wrote_bytes += n
        return n

    def read(self, size: int = -1):
        out = self._inner.read(size)
        if out:
            self.read_bytes += len(out)
        self.t_verify_end = time.perf_counter()
        return out

    def seek(self, offset: int, whence: int = 0):
        # drive_eraser.py calls f.seek(0) right after _flush_and_drop_cache(f)
        # and immediately before verify_t0 = time.monotonic() / verify_pass().
        if (
            offset == 0
            and whence == 0
            and self.wrote_bytes > 0
            and self.read_bytes == 0
            and self.t_write_end is None
        ):
            now = time.perf_counter()
            self.t_write_end = now
            self.t_verify_start = now
        return self._inner.seek(offset, whence)

    def flush(self):
        return self._inner.flush()

    def fileno(self) -> int:
        return self._inner.fileno()

    def __getattr__(self, name: str):
        return getattr(self._inner, name)


class _TimingBackend(DeviceBackend):
    """Delegates all operations to the real backend while timing open_raw() I/O phases."""

    def __init__(self, inner: DeviceBackend) -> None:
        self._inner = inner
        self.last_proxy: _TimingFileProxy | None = None
        self.last_close_end: float | None = None

    def list_devices(self) -> list[DeviceInfo]:
        return self._inner.list_devices()

    def get_device_info(self, path: str) -> DeviceInfo:
        return self._inner.get_device_info(path)

    def is_system_drive(self, info: DeviceInfo) -> bool:
        return self._inner.is_system_drive(info)

    def prepare_for_raw_write(self, info: DeviceInfo) -> list[str]:
        return self._inner.prepare_for_raw_write(info)

    @contextlib.contextmanager
    def open_raw(self, info: DeviceInfo, mode: str):
        with self._inner.open_raw(info, mode) as f:
            proxy = _TimingFileProxy(f)
            self.last_proxy = proxy
            try:
                yield proxy
            finally:
                self.last_close_end = time.perf_counter()


def _create_random_image(path: Path, size_bytes: int, chunk_size: int = CHUNK_SIZE) -> None:
    remaining = size_bytes
    with open(path, "wb") as f:
        while remaining > 0:
            n = min(chunk_size, remaining)
            f.write(os.urandom(n))
            remaining -= n
        f.flush()
        os.fsync(f.fileno())


def _confirm_all_zeros(path: Path, expected_size: int, chunk_size: int = CHUNK_SIZE) -> dict:
    zero_block = b"\x00" * chunk_size
    bytes_checked = 0
    nonzero_chunks = 0
    first_nonzero_offset: int | None = None

    with open(path, "rb") as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            expected = zero_block if len(chunk) == chunk_size else (b"\x00" * len(chunk))
            if chunk != expected:
                nonzero_chunks += 1
                if first_nonzero_offset is None:
                    for idx, b in enumerate(chunk):
                        if b != 0:
                            first_nonzero_offset = bytes_checked + idx
                            break
            bytes_checked += len(chunk)

    return {
        "all_zeros": (bytes_checked == expected_size and nonzero_chunks == 0),
        "bytes_checked": bytes_checked,
        "expected_size": expected_size,
        "nonzero_chunks": nonzero_chunks,
        "first_nonzero_offset": first_nonzero_offset,
    }


def _attach_raw_image(image_path: Path) -> str:
    res = subprocess.run(
        [
            "hdiutil",
            "attach",
            "-imagekey",
            "diskimage-class=CRawDiskImage",
            "-nomount",
            str(image_path),
        ],
        capture_output=True,
        text=True,
        timeout=60.0,
    )
    if res.returncode != 0:
        raise RuntimeError(f"hdiutil attach failed for {image_path}: {res.stderr.strip()}")
    lines = [ln.strip() for ln in res.stdout.splitlines() if ln.strip()]
    if not lines:
        raise RuntimeError(f"hdiutil attach produced no device node for {image_path}")
    dev_node = lines[0].split()[0]
    if not dev_node.startswith("/dev/disk"):
        raise RuntimeError(f"unexpected hdiutil attach device node {dev_node!r}")
    return dev_node


def _detach_device(dev_node: str) -> None:
    res = subprocess.run(["hdiutil", "detach", dev_node], capture_output=True, text=True, timeout=60.0)
    if res.returncode == 0:
        return
    time.sleep(0.5)
    res2 = subprocess.run(["hdiutil", "detach", dev_node], capture_output=True, text=True, timeout=60.0)
    if res2.returncode == 0:
        return
    res3 = subprocess.run(["hdiutil", "detach", "-force", dev_node], capture_output=True, text=True, timeout=60.0)
    if res3.returncode != 0:
        raise RuntimeError(f"failed to detach {dev_node}: {res3.stderr.strip() or res2.stderr.strip()}")


def _parse_dc3dd_log(log_text: str) -> dict:
    copied_matches = _COPIED_RE.findall(log_text)
    hashed_matches = _HASHED_RE.findall(log_text)
    bytes_written = int(copied_matches[-1][0]) if copied_matches else None
    copy_s = float(copied_matches[-1][1]) if copied_matches else None
    bytes_verified = int(hashed_matches[-1][0]) if hashed_matches else None
    hash_s = float(hashed_matches[-1][1]) if hashed_matches else None

    in_sec_m = _INPUT_SECTORS_RE.search(log_text)
    in_hash_m = _INPUT_HASH_RE.search(log_text)
    out_m = _OUTPUT_RE.search(log_text)

    input_sectors = int(in_sec_m.group(1)) if in_sec_m else None
    input_sha256 = in_hash_m.group(1).lower() if in_hash_m else None
    output_sectors = int(out_m.group(1)) if out_m else None
    output_status = out_m.group(2).strip().lower() if out_m else None
    output_sha256 = out_m.group(3).lower() if out_m else None

    hash_match = bool(
        output_status == "ok"
        and input_sha256
        and output_sha256
        and input_sha256 == output_sha256
    )
    return {
        "bytes_written": bytes_written,
        "copy_s": copy_s,
        "bytes_verified": bytes_verified,
        "hash_s": hash_s,
        "input_sectors": input_sectors,
        "input_sha256": input_sha256,
        "output_sectors": output_sectors,
        "output_status": output_status,
        "output_sha256": output_sha256,
        "hash_match": hash_match,
    }


def _resolve_dc3dd(explicit_path: str | None) -> tuple[str, str]:
    candidate = explicit_path or (DEFAULT_DC3DD_BIN if Path(DEFAULT_DC3DD_BIN).exists() else shutil.which("dc3dd"))
    if not candidate or not Path(candidate).exists():
        raise FileNotFoundError("dc3dd binary not found (checked /opt/homebrew/bin/dc3dd and PATH)")
    ver = subprocess.run([candidate, "--version"], capture_output=True, text=True, timeout=10.0)
    first_line = (ver.stdout or ver.stderr).splitlines()[0].strip() if (ver.stdout or ver.stderr) else "unknown"
    return str(candidate), first_line


def _run_dc3dd_once(
    *,
    dc3dd_bin: str,
    work_dir: Path,
    size_bytes: int,
    size_label: str,
    phase: str,
    run_idx: int,
    node_kind: str,
) -> dict:
    img_path = work_dir / f"dc3dd_{size_label.replace(' ', '_')}_{phase}_{run_idx}.img"
    log_path = work_dir / f"dc3dd_{size_label.replace(' ', '_')}_{phase}_{run_idx}.log"
    _create_random_image(img_path, size_bytes)
    dev_node = _attach_raw_image(img_path)
    target_node = dev_node.replace("/dev/disk", "/dev/rdisk", 1) if node_kind == "rdisk" else dev_node
    print(
        f"  [dc3dd][{size_label}][{phase} #{run_idx}] attached {dev_node} (target={target_node})",
        flush=True,
    )
    try:
        try:
            t0 = time.perf_counter()
            proc = subprocess.run(
                [dc3dd_bin, f"hwipe={target_node}", "hash=sha256", f"bufsz={DC3DD_BUFSZ}", f"log={log_path}"],
                capture_output=True,
                text=True,
                timeout=3600.0,
            )
            wall_s = time.perf_counter() - t0
            log_text = log_path.read_text(encoding="utf-8", errors="replace") if log_path.exists() else ""
            parsed = _parse_dc3dd_log(log_text)
        finally:
            _detach_device(dev_node)

        zero_check = _confirm_all_zeros(img_path, size_bytes)
    finally:
        img_path.unlink(missing_ok=True)
        log_path.unlink(missing_ok=True)

    ok = (
        proc.returncode == 0
        and parsed["hash_match"]
        and parsed["bytes_written"] == size_bytes
        and parsed["bytes_verified"] == size_bytes
        and zero_check["all_zeros"]
    )
    if not ok:
        raise RuntimeError(
            f"dc3dd run failed ({size_label} {phase} #{run_idx}): rc={proc.returncode}, "
            f"parsed={parsed}, zero_check={zero_check}, stderr={proc.stderr.strip()}"
        )

    return {
        "run_index": run_idx,
        "attached_node": dev_node,
        "io_node": target_node,
        "returncode": proc.returncode,
        "ok": ok,
        "write_s": round(parsed["copy_s"], 6),
        "verify_s": round(parsed["hash_s"], 6),
        "wall_s": round(wall_s, 6),
        "bytes_written": parsed["bytes_written"],
        "bytes_verified": parsed["bytes_verified"],
        "hash_match": parsed["hash_match"],
        "input_sha256": parsed["input_sha256"],
        "output_sha256": parsed["output_sha256"],
        "all_zeros_confirmed": zero_check["all_zeros"],
    }


def _run_vera_once(
    *,
    work_dir: Path,
    size_bytes: int,
    size_label: str,
    phase: str,
    run_idx: int,
    standard_id: str,
) -> dict:
    img_path = work_dir / f"vera_{size_label.replace(' ', '_')}_{phase}_{run_idx}.img"
    ledger_path = work_dir / f"vera_{size_label.replace(' ', '_')}_{phase}_{run_idx}.sqlite3"
    _create_random_image(img_path, size_bytes)
    dev_node: str | None = _attach_raw_image(img_path)
    real_backend = get_backend()
    timing_backend = _TimingBackend(real_backend)
    try:
        try:
            dev_info = real_backend.get_device_info(dev_node)
            verdict = classify_target(dev_info, real_backend)
            if verdict.allowed:
                target_info = dev_info
                io_node = dev_node.replace("/dev/disk", "/dev/rdisk", 1)
                target_kind = "attached_raw_device"
                print(
                    f"  [VERA][{size_label}][{phase} #{run_idx}] attached {dev_node} "
                    f"(allowed: {verdict.reason}; open_raw={io_node})",
                    flush=True,
                )
            else:
                _detach_device(dev_node)
                dev_node = None
                target_info = disk_image_info(str(img_path))
                io_node = str(img_path)
                target_kind = "disk_image_file_fallback"
                print(
                    f"  [VERA][{size_label}][{phase} #{run_idx}] device refused ({verdict.reason}); "
                    f"using image file {io_node}",
                    flush=True,
                )

            ledger = AuditLedger(ledger_path, hmac_key=_HERMETIC_KEY)
            try:
                t0 = time.perf_counter()
                res = run_drive_erase(
                    target_info,
                    timing_backend,
                    standard_id,
                    ledger,
                    simulation_mode=False,
                    user_confirmed=True,
                    verify_fraction=1.0,
                )
                wall_s = time.perf_counter() - t0
                erase_entries = [e for e in ledger.get_entries() if e.action == "drive_erase"]
                ledger_pass = erase_entries[-1].payload["passes"][0]
                ledger_duration_s = erase_entries[-1].payload["duration_s"]
            finally:
                ledger.close()
        finally:
            if dev_node is not None:
                _detach_device(dev_node)

        zero_check = _confirm_all_zeros(img_path, size_bytes)
    finally:
        img_path.unlink(missing_ok=True)
        for p in (ledger_path, Path(f"{ledger_path}-wal"), Path(f"{ledger_path}-shm")):
            p.unlink(missing_ok=True)

    proxy = timing_backend.last_proxy
    if proxy is None or proxy.t_write_end is None or proxy.t_verify_start is None or proxy.t_verify_end is None:
        raise RuntimeError("VERA timing proxy did not capture write/verify boundaries")

    write_s = proxy.t_write_end - proxy.t_open
    verify_s = proxy.t_verify_end - proxy.t_verify_start
    pass_res = res.pass_results[0]
    ok = res.ok and pass_res.ok and len(pass_res.failures) == 0 and zero_check["all_zeros"]
    if not ok:
        raise RuntimeError(f"VERA run failed ({size_label} {phase} #{run_idx}): error={res.error}, zero={zero_check}")

    return {
        "run_index": run_idx,
        "attached_node": dev_node,
        "io_node": io_node,
        "target_kind": target_kind,
        "safety_verdict": verdict.reason,
        "prepare_actions": res.prepare_actions,
        "ok": ok,
        "write_s": round(write_s, 6),
        "verify_s": round(verify_s, 6),
        "wall_s": round(wall_s, 6),
        "ledger_write_s": ledger_pass["write_s"],
        "ledger_verify_s": ledger_pass["verify_s"],
        "ledger_duration_s": ledger_duration_s,
        "verification_mode": pass_res.verification_mode,
        "sampling_policy": pass_res.sampling_policy,
        "samples_checked": pass_res.samples_checked,
        "total_blocks": pass_res.total_blocks,
        "failures": len(pass_res.failures),
        "coverage_upper_bound": pass_res.coverage_upper_bound,
        "all_zeros_confirmed": zero_check["all_zeros"],
    }


def _summarize_runs(runs: list[dict], size_bytes: int) -> dict:
    def _stats(vals: list[float]) -> dict:
        return {
            "mean": round(statistics.mean(vals), 6),
            "stdev": round(statistics.stdev(vals), 6) if len(vals) >= 2 else 0.0,
            "min": round(min(vals), 6),
            "median": round(statistics.median(vals), 6),
            "max": round(max(vals), 6),
        }

    def _tput(times: list[float]) -> dict:
        mb = size_bytes / 1_000_000.0
        rates = [mb / t for t in times]
        return {
            "mean": round(statistics.mean(rates), 2),
            "stdev": round(statistics.stdev(rates), 2) if len(rates) >= 2 else 0.0,
            "min": round(min(rates), 2),
            "median": round(statistics.median(rates), 2),
            "max": round(max(rates), 2),
            "from_mean_s": round(mb / statistics.mean(times), 2),
        }

    write_times = [r["write_s"] for r in runs]
    verify_times = [r["verify_s"] for r in runs]
    wall_times = [r["wall_s"] for r in runs]
    return {
        "repeats": len(runs),
        "all_ok": all(r["ok"] for r in runs),
        "all_zeros_confirmed": all(r["all_zeros_confirmed"] for r in runs),
        "io_nodes": sorted({r["io_node"] for r in runs}),
        "write_s": _stats(write_times),
        "verify_s": _stats(verify_times),
        "wall_s": _stats(wall_times),
        "write_mb_s": _tput(write_times),
        "verify_mb_s": _tput(verify_times),
        "wall_mb_s": _tput(wall_times),
        "runs": runs,
    }


def _build_capability_matrix(dc3dd_16m_ok: bool | None, vera_16m_ok: bool | None) -> list[dict]:
    return [
        {
            "capability": "Zero / pattern fill read-back",
            "dc3dd": "Yes (hwipe SHA-256 of device vs 00 / pat= / tpat=)",
            "vera": "Yes (verify_pass constant mode: is_constant_fill)",
            "status": (
                "Clean 16 MiB zero-fill wipe passed on both (independent zero-check OK); "
                "un-overwritten residue cannot be injected under full overwrite — by design (not measured)"
                if (dc3dd_16m_ok and vera_16m_ok)
                else "by design (not measured)"
            ),
        },
        {
            "capability": "Random fill exact read-back (recorded seed)",
            "dc3dd": "No (hwipe supports zeros or fixed pat=/tpat= only)",
            "vera": "Yes (AES-CTR / SHA256-CTR keystream from recorded seed)",
            "status": "by design (not measured)",
        },
        {
            "capability": "Sampling with statistical bound",
            "dc3dd": "No (full-device hash only)",
            "vera": "Yes (capacity_aware / target_bound 95% hypergeometric upper bound)",
            "status": "by design (not measured)",
        },
        {
            "capability": "Post-wipe recovery-engine scan",
            "dc3dd": "No",
            "vera": "Yes (pytsk3, PhotoRec, PngGapEngine, bulk_extractor)",
            "status": "by design (not measured)",
        },
    ]


def _macos_version_str() -> str:
    try:
        p = subprocess.run(["sw_vers"], capture_output=True, text=True, timeout=5.0)
        parts = {}
        for line in p.stdout.splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                parts[k.strip()] = v.strip()
        if parts:
            return f"{parts.get('ProductName', 'macOS')} {parts.get('ProductVersion', '')} ({parts.get('BuildVersion', '')})".strip()
    except OSError:
        pass
    return platform.platform()


def run_baseline(
    out_dir: Path,
    *,
    sizes: list[int],
    warmup: int = DEFAULT_WARMUP,
    repeats: int = DEFAULT_REPEATS,
    standard_id: str = STANDARD_NIST_800_88_CLEAR,
    dc3dd_bin_arg: str | None = None,
    dc3dd_node_kind: str = "rdisk",
) -> dict:
    if warmup < 0:
        raise ValueError(f"warmup must be >= 0, got {warmup}")
    if repeats < 1:
        raise ValueError(f"repeats must be >= 1, got {repeats}")

    dc3dd_bin, dc3dd_version = _resolve_dc3dd(dc3dd_bin_arg)
    out_dir.mkdir(parents=True, exist_ok=True)
    run_date = datetime.now().astimezone().isoformat(timespec="seconds")
    t_total = time.perf_counter()

    size_results: list[dict] = []
    dc3dd_16m_ok: bool | None = None
    vera_16m_ok: bool | None = None

    with tempfile.TemporaryDirectory(prefix="vera_dc3dd_baseline_") as tmp:
        work_dir = Path(tmp)
        for size_bytes in sizes:
            size_label = _format_size_label(size_bytes)
            print(f"\n=== {size_label} ({size_bytes:,} bytes), warmup={warmup}, repeats={repeats} ===", flush=True)

            for w_idx in range(warmup):
                _run_dc3dd_once(
                    dc3dd_bin=dc3dd_bin,
                    work_dir=work_dir,
                    size_bytes=size_bytes,
                    size_label=size_label,
                    phase="warmup",
                    run_idx=w_idx,
                    node_kind=dc3dd_node_kind,
                )
            dc3dd_runs = [
                _run_dc3dd_once(
                    dc3dd_bin=dc3dd_bin,
                    work_dir=work_dir,
                    size_bytes=size_bytes,
                    size_label=size_label,
                    phase="timed",
                    run_idx=r_idx,
                    node_kind=dc3dd_node_kind,
                )
                for r_idx in range(repeats)
            ]

            for w_idx in range(warmup):
                _run_vera_once(
                    work_dir=work_dir,
                    size_bytes=size_bytes,
                    size_label=size_label,
                    phase="warmup",
                    run_idx=w_idx,
                    standard_id=standard_id,
                )
            vera_runs = [
                _run_vera_once(
                    work_dir=work_dir,
                    size_bytes=size_bytes,
                    size_label=size_label,
                    phase="timed",
                    run_idx=r_idx,
                    standard_id=standard_id,
                )
                for r_idx in range(repeats)
            ]

            dc3dd_summary = _summarize_runs(dc3dd_runs, size_bytes)
            vera_summary = _summarize_runs(vera_runs, size_bytes)
            if size_bytes == 16 * 1024 * 1024:
                dc3dd_16m_ok = dc3dd_summary["all_ok"]
                vera_16m_ok = vera_summary["all_ok"]

            size_results.append({
                "size_bytes": size_bytes,
                "size_label": size_label,
                "dc3dd": dc3dd_summary,
                "vera": vera_summary,
            })

    total_wall_s = round(time.perf_counter() - t_total, 4)
    vera_target_kinds = sorted({
        r["target_kind"] for sr in size_results for r in sr["vera"]["runs"]
    })
    payload = {
        "environment": {
            "date": run_date,
            "macos_version": _macos_version_str(),
            "platform": platform.platform(),
            "machine": platform.machine(),
            "python_version": platform.python_version(),
            "dc3dd_bin": dc3dd_bin,
            "dc3dd_version": dc3dd_version,
            "vera_standard": standard_id,
            "vera_verify_fraction": 1.0,
            "vera_chunk_size_bytes": CHUNK_SIZE,
            "warmup": warmup,
            "repeats": repeats,
            "sizes_bytes": sizes,
            "io_path_per_tool": {
                "dc3dd": f"/dev/{dc3dd_node_kind}N (via hdiutil attach -imagekey diskimage-class=CRawDiskImage -nomount)",
                "vera": (
                    "/dev/diskN -> /dev/rdiskN via MacOSDeviceBackend.open_raw()"
                    if vera_target_kinds == ["attached_raw_device"]
                    else f"mixed: {vera_target_kinds}"
                ),
            },
            "total_wall_time_s": total_wall_s,
        },
        "sizes": size_results,
        "capability_matrix": _build_capability_matrix(dc3dd_16m_ok, vera_16m_ok),
    }
    (out_dir / "results.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    md = format_markdown(payload)
    (out_dir / "results.md").write_text(md + "\n", encoding="utf-8")
    return payload


def format_markdown(payload: dict) -> str:
    env = payload["environment"]
    lines = [
        "# dc3dd vs VERA Zero-Fill + Full Read-Back Baseline",
        "",
        (
            f"Date: `{env['date']}` | OS: `{env['macos_version']}` | "
            f"`{env['dc3dd_version']}` | Python: `{env['python_version']}` | "
            f"VERA standard: `{env['vera_standard']}` (`verify_fraction=1.0`) | "
            f"Warmup: `{env['warmup']}` | Repeats: `{env['repeats']}` | "
            f"Total wall time: `{env['total_wall_time_s']:.2f} s`"
        ),
        "",
        f"- **dc3dd I/O path**: `{env['io_path_per_tool']['dc3dd']}`",
        f"- **VERA I/O path**: `{env['io_path_per_tool']['vera']}`",
        "",
        "## Timing & Throughput (decimal MB/s = bytes / 1e6 / s)",
        "",
        "| Size | Tool | Phase | Mean (s) | SD (s) | Min (s) | Median (s) | Max (s) | Mean Rate (MB/s) | Median Rate (MB/s) | Verified & Zeroed |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for sr in payload["sizes"]:
        sz = sr["size_label"]
        for tool_key, tool_label in (("dc3dd", "dc3dd hwipe"), ("vera", "VERA")):
            tool = sr[tool_key]
            ok_str = "yes" if (tool["all_ok"] and tool["all_zeros_confirmed"]) else "NO"
            for phase_key, rate_key, phase_label in (
                ("write_s", "write_mb_s", "Write"),
                ("verify_s", "verify_mb_s", "Verify"),
                ("wall_s", "wall_mb_s", "Total (wall)"),
            ):
                t = tool[phase_key]
                r = tool[rate_key]
                lines.append(
                    f"| {sz} | {tool_label} | {phase_label} "
                    f"| {t['mean']:.4f} | {t['stdev']:.4f} | {t['min']:.4f} | {t['median']:.4f} | {t['max']:.4f} "
                    f"| {r['mean']:.2f} | {r['median']:.2f} | {ok_str} |"
                )

    lines.extend([
        "",
        "## Verification Capability Matrix",
        "",
        "| Capability | dc3dd (`hwipe`) | VERA | Status in This Study |",
        "|---|---|---|---|",
    ])
    for row in payload["capability_matrix"]:
        lines.append(f"| {row['capability']} | {row['dc3dd']} | {row['vera']} | {row['status']} |")
    lines.extend([
        "",
        "## Measurement Notes",
        "",
        "- `dc3dd` `Write` and `Verify` times are parsed from its `copied (100%)` and `hashed (100%)` log lines; `dc3dd` overlaps/pipelines `hwipe` hashing with writes, so `Verify` can reflect only the post-copy tail while `Total (wall)` captures end-to-end wipe + hash verification.",
        "- `VERA` `Write` (`write_pass` + flush/`F_FULLFSYNC`) and `Verify` (`verify_pass`) are measured via high-resolution `perf_counter` hooks around `open_raw()`, because `drive_eraser.py` rounds `write_s`/`verify_s` to 0.1 s in the audit ledger; `Total (wall)` also includes `diskutil unmountDisk` and `AuditLedger` SQLite appends.",
        "",
    ])
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Benchmark dc3dd hwipe vs VERA zero-fill + full verify.")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR, help="Output directory (default: study/dc3dd_baseline)")
    parser.add_argument("--sizes", type=str, default="16M,512M,2G", help="Comma-separated sizes (default: 16M,512M,2G)")
    parser.add_argument("--warmup", type=int, default=DEFAULT_WARMUP, help="Discarded warmup runs per (tool, size) (default: 1)")
    parser.add_argument("--repeats", type=int, default=DEFAULT_REPEATS, help="Timed repeats per (tool, size) (default: 5)")
    parser.add_argument(
        "--standard",
        choices=(STANDARD_NIST_800_88_CLEAR, STANDARD_SINGLE_PASS_ZERO),
        default=STANDARD_NIST_800_88_CLEAR,
        help=f"VERA single-pass zero standard (default: {STANDARD_NIST_800_88_CLEAR})",
    )
    parser.add_argument("--dc3dd-bin", type=str, default=None, help="Path to dc3dd binary (default: /opt/homebrew/bin/dc3dd)")
    parser.add_argument(
        "--dc3dd-node-kind",
        choices=("rdisk", "disk"),
        default="rdisk",
        help="Device node kind for dc3dd (default: rdisk)",
    )
    args = parser.parse_args(argv)
    if args.warmup < 0:
        parser.error("--warmup must be >= 0")
    if args.repeats < 1:
        parser.error("--repeats must be >= 1")
    sizes = [parse_size_arg(part) for part in args.sizes.split(",") if part.strip()]

    payload = run_baseline(
        args.out_dir,
        sizes=sizes,
        warmup=args.warmup,
        repeats=args.repeats,
        standard_id=args.standard,
        dc3dd_bin_arg=args.dc3dd_bin,
        dc3dd_node_kind=args.dc3dd_node_kind,
    )
    print("\n" + format_markdown(payload))
    print(f"JSON written to: {args.out_dir / 'results.json'}")
    print(f"Markdown written to: {args.out_dir / 'results.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
