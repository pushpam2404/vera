"""Test-plan step H4: compare a device (or image) against the expected random-pass keystream.

Usage:
    sudo .venv/bin/python -m scripts.experiments.readback_check \\
        --device /dev/rdisk5 --seed-hex <run.json erase.passes[-1].seed_hex> \\
        --algorithm aes-ctr --size <device.size_bytes> [--json-out readback.json]

    sudo .venv/bin/python -m scripts.experiments.readback_check \\
        --device /dev/disk5 --compare-buffered 64 [--json-out buffered.json]
        (or --buffered-path A --raw-path B --compare-buffered 64)

Keystream mode regenerates `keystream_with_algorithm(seed, offset, n)` with
absolute offsets from 0, exactly as `writer.write_pass()` does, and compares it
against the target in chunks. Use the `seed_hex` / `keystream_algorithm` that
run.json records for the pass: this only makes sense when the FINAL pass was
the random one (DoD 5220.22-M, single_pass_random), because later passes
overwrite earlier ones. It also works on a plain file such as `after.img`.

`--compare-buffered N` reads the first N MiB from /dev/diskN (buffered) and
/dev/rdiskN (raw) and reports whether they differ. Read-only: the target is
never opened for writing. Tested on image files only; not yet run against a
physical /dev/rdisk device.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from app.core.erasure.keystream import keystream_with_algorithm

DEFAULT_CHUNK = 4 * 1024 * 1024
_RAW_ALIGN = 512


def _is_raw_device(path: str) -> bool:
    return path.startswith("/dev/rdisk")


def _read_exact(f, n: int) -> bytes:
    buf = bytearray()
    while len(buf) < n:
        part = f.read(n - len(buf))
        if not part:
            break
        buf += part
    return bytes(buf)


def _diff_count(a: bytes, b: bytes) -> tuple[int, int]:
    """(mismatching bytes, first mismatch index) for equal-length a, b that differ."""
    try:
        import numpy as np

        ne = np.frombuffer(a, dtype=np.uint8) != np.frombuffer(b, dtype=np.uint8)
        idx = np.flatnonzero(ne)
        return int(idx.size), int(idx[0])
    except ImportError:
        first = -1
        count = 0
        for i, (x, y) in enumerate(zip(a, b)):
            if x != y:
                count += 1
                if first < 0:
                    first = i
        return count, first


def keystream_readback(
    device: str, seed: bytes, algorithm: str, size: int, chunk_size: int = DEFAULT_CHUNK
) -> dict:
    if _is_raw_device(device) and (size % _RAW_ALIGN or chunk_size % _RAW_ALIGN):
        raise ValueError(f"raw devices need --size and chunk size to be multiples of {_RAW_ALIGN}")
    compared = mismatched = 0
    first_mismatch: int | None = None
    short_read = False
    t0 = time.monotonic()
    with open(device, "rb", buffering=0) as f:
        offset = 0
        while offset < size:
            n = min(chunk_size, size - offset)
            got = _read_exact(f, n)
            expected, _ = keystream_with_algorithm(seed, offset, len(got), algorithm=algorithm)
            if got != expected:
                count, idx = _diff_count(got, expected)
                mismatched += count
                if first_mismatch is None:
                    first_mismatch = offset + idx
            compared += len(got)
            offset += len(got)
            if len(got) < n:
                short_read = True
                break
    elapsed = time.monotonic() - t0
    return {
        "mode": "keystream",
        "device": device,
        "algorithm": algorithm,
        "seed_hex": seed.hex(),
        "size_requested": size,
        "bytes_compared": compared,
        "short_read": short_read,
        "mismatching_bytes": mismatched,
        "first_mismatch_offset": first_mismatch,
        "match": mismatched == 0 and not short_read,
        "elapsed_s": round(elapsed, 3),
        "throughput_mib_s": round(compared / (1024 * 1024) / elapsed, 2) if elapsed > 0 else None,
    }


def compare_buffered(buffered_path: str, raw_path: str, nbytes: int, chunk_size: int = DEFAULT_CHUNK) -> dict:
    if nbytes % _RAW_ALIGN or chunk_size % _RAW_ALIGN:
        raise ValueError(f"byte count and chunk size must be multiples of {_RAW_ALIGN}")
    compared = mismatched = 0
    first_mismatch: int | None = None
    t0 = time.monotonic()
    with open(buffered_path, "rb", buffering=0) as fb, open(raw_path, "rb", buffering=0) as fr:
        offset = 0
        while offset < nbytes:
            n = min(chunk_size, nbytes - offset)
            a, b = _read_exact(fb, n), _read_exact(fr, n)
            m = min(len(a), len(b))
            if a[:m] != b[:m]:
                count, idx = _diff_count(a[:m], b[:m])
                mismatched += count
                if first_mismatch is None:
                    first_mismatch = offset + idx
            compared += m
            offset += m
            if m < n:
                break
    elapsed = time.monotonic() - t0
    return {
        "mode": "compare_buffered",
        "buffered_path": buffered_path,
        "raw_path": raw_path,
        "bytes_requested": nbytes,
        "bytes_compared": compared,
        "mismatching_bytes": mismatched,
        "first_mismatch_offset": first_mismatch,
        "differ": mismatched > 0,
        "elapsed_s": round(elapsed, 3),
    }


def _derive_pair(device: str) -> tuple[str, str]:
    if device.startswith("/dev/rdisk"):
        return device.replace("/dev/rdisk", "/dev/disk", 1), device
    if device.startswith("/dev/disk"):
        return device, device.replace("/dev/disk", "/dev/rdisk", 1)
    raise ValueError("--compare-buffered needs a /dev/diskN or /dev/rdiskN path, or --buffered-path/--raw-path")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Read back a wiped device and compare it to the expected keystream.")
    ap.add_argument("--device", help="Device (/dev/rdiskN recommended) or image file")
    ap.add_argument("--seed-hex", help="Pass seed from run.json erase.passes[].seed_hex")
    ap.add_argument("--algorithm", choices=["aes-ctr", "sha256-ctr"], help="Keystream algorithm from run.json")
    ap.add_argument("--size", type=int, help="Bytes to compare (device.size_bytes for a full check)")
    ap.add_argument("--chunk-mib", type=int, default=4, help="Read chunk size in MiB (default 4)")
    ap.add_argument("--compare-buffered", type=int, metavar="MIB", help="Compare first MIB MiB of /dev/diskN vs /dev/rdiskN")
    ap.add_argument("--buffered-path", help="Override the buffered path for --compare-buffered")
    ap.add_argument("--raw-path", help="Override the raw path for --compare-buffered")
    ap.add_argument("--json-out", type=Path, help="Write the JSON result here too")
    args = ap.parse_args(argv)
    chunk = args.chunk_mib * 1024 * 1024

    if args.compare_buffered is not None:
        if args.buffered_path and args.raw_path:
            buffered, raw = args.buffered_path, args.raw_path
        elif args.device:
            buffered, raw = _derive_pair(args.device)
        else:
            ap.error("--compare-buffered needs --device or both --buffered-path and --raw-path")
        result = compare_buffered(buffered, raw, args.compare_buffered * 1024 * 1024, chunk)
        ok = True
    else:
        if not (args.device and args.seed_hex and args.algorithm and args.size):
            ap.error("keystream mode needs --device, --seed-hex, --algorithm and --size")
        result = keystream_readback(args.device, bytes.fromhex(args.seed_hex), args.algorithm, args.size, chunk)
        ok = result["match"]

    text = json.dumps(result, indent=2)
    print(text)
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(text + "\n", encoding="utf-8")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
