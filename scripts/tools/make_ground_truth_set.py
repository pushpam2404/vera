"""Write a mixed set of ground-truth files plus a manifest for erase_study --ground-truth.

Usage:
    .venv/bin/python -m scripts.tools.make_ground_truth_set --out ./gt --count 8 [--seed 1]

Writes OUT/files/ (PNG, JPEG, PDF and plain .txt, rotating in that order, each
with unique content) and OUT/manifest.json:
    [{"name", "sha256", "size", "kind"}, ...]

Copy only OUT/files/ onto the stick (then delete some of them if you want
deleted-file ground truth), eject cleanly, and pass OUT/manifest.json to
`scripts.experiments.erase_study --ground-truth`.

PNG/JPEG use Pillow when installed (it ships with reportlab). Without Pillow,
PNGs are written by a pure-zlib encoder and JPEGs are skipped with a warning.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import struct
import sys
import zlib
from pathlib import Path

from tests.fixtures.negative_controls import build_minimal_pdf

_KINDS = ("png", "jpeg", "pdf", "txt")


def _noise_rgb(rng: random.Random, w: int, h: int) -> bytes:
    return rng.randbytes(w * h * 3)


def _png_pure(w: int, h: int, rgb: bytes) -> bytes:
    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    raw = b"".join(b"\x00" + rgb[y * w * 3 : (y + 1) * w * 3] for y in range(h))
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")


def _image_bytes(kind: str, rng: random.Random, w: int, h: int) -> bytes | None:
    rgb = _noise_rgb(rng, w, h)
    try:
        from io import BytesIO

        from PIL import Image
    except ImportError:
        if kind == "png":
            return _png_pure(w, h, rgb)
        return None
    buf = BytesIO()
    Image.frombytes("RGB", (w, h), rgb).save(buf, format="PNG" if kind == "png" else "JPEG", quality=90)
    return buf.getvalue()


def make_ground_truth_set(out_dir: Path, count: int, seed: int = 1, image_px: int = 160) -> list[dict]:
    files_dir = out_dir / "files"
    files_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)
    manifest: list[dict] = []
    for i in range(count):
        kind = _KINDS[i % len(_KINDS)]
        tag = f"VERA-GT seed={seed} file={i:03d}"
        if kind in ("png", "jpeg"):
            data = _image_bytes(kind, rng, image_px, image_px)
            if data is None:
                print(f"warning: Pillow not installed, skipping JPEG #{i}", file=sys.stderr)
                continue
            ext = "png" if kind == "png" else "jpg"
        elif kind == "pdf":
            data, ext = build_minimal_pdf(tag.encode("ascii")), "pdf"
        else:
            line = f"{tag} plain-text ground truth line\n".encode("ascii")
            data, ext = line * 200 + rng.randbytes(16).hex().encode("ascii") + b"\n", "txt"
        name = f"gt_{i:03d}.{ext}"
        (files_dir / name).write_bytes(data)
        manifest.append({"name": name, "sha256": hashlib.sha256(data).hexdigest(), "size": len(data), "kind": kind})
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Write N mixed ground-truth files + manifest.json.")
    ap.add_argument("--out", required=True, type=Path, help="Output folder (files/ + manifest.json)")
    ap.add_argument("--count", type=int, default=8, help="Number of files (default 8)")
    ap.add_argument("--seed", type=int, default=1, help="RNG seed for unique, reproducible content")
    args = ap.parse_args(argv)
    manifest = make_ground_truth_set(args.out, args.count, args.seed)
    print(f"wrote {len(manifest)} files to {args.out / 'files'}; manifest {args.out / 'manifest.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
