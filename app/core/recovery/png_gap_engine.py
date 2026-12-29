"""Pure-Python Garfinkel-style PNG bifragment gap-carving recovery engine.

Streams a disk image or device in fixed-size chunks to locate PNG signatures
and ``IEND`` chunk ends (including those spanning chunk read boundaries),
pairs headers with following ``IEND`` ends within ``carve_png_bifragment_gap``'s
bounds, and extracts only PNGs that validate structurally, whether whole or
split by a gap. A whole PNG may also be listed by ``pytsk3`` / ``PhotoRec``.

Total work is capped at ``max_pairs`` (default ``DEFAULT_MAX_PAIRS = 2000``)
header/footer pair evaluations per scan; stopping there with nothing found raises.
"""
from __future__ import annotations

import bisect
from pathlib import Path

from app.core.recovery.engine_base import RecoveredFileCandidate, RecoveryEngine
from app.core.recovery.reassembly import (
    DEFAULT_MAX_CANDIDATES,
    DEFAULT_MAX_GAP_BYTES,
    DEFAULT_MAX_SPAN_BYTES,
    PNG_HEADER,
    PNG_IEND_CHUNK,
    _MIN_PNG_BYTES,
    carve_png_bifragment_gap,
    validate_png_bytes,
)
from app.utils.logging_setup import get_logger

logger = get_logger(__name__)

DEFAULT_SCAN_CHUNK_BYTES = 4 * 1024 * 1024  # 4 MiB streaming read buffer
DEFAULT_MAX_PAIRS = 2_000  # hard cap on (header, footer) pairs evaluated per scan
DEFAULT_CLUSTER_SIZES: tuple[int, ...] = (4096, 512)


def _find_all_in_buffer(
    buf: bytes,
    needle: bytes,
    start_idx: int,
    buf_base: int,
    out: list[int],
    offset_adjust: int = 0,
) -> None:
    idx = buf.find(needle, start_idx)
    while idx != -1:
        pos = buf_base + idx + offset_adjust
        if not out or pos > out[-1]:
            out.append(pos)
        idx = buf.find(needle, idx + 1)


def _scan_markers(src, chunk_size: int) -> tuple[list[int], list[int]]:
    """Stream `src` in `chunk_size` chunks and return sorted
    `(header_offsets, footer_end_offsets)` where `footer_end_offsets` points
    immediately after the 12-byte ``PNG_IEND_CHUNK``.
    """
    header_offsets: list[int] = []
    footer_end_offsets: list[int] = []

    overlap = max(len(PNG_HEADER), len(PNG_IEND_CHUNK)) - 1
    tail = b""
    chunk_offset = 0

    while True:
        chunk = src.read(chunk_size)
        if not chunk:
            break

        buf = tail + chunk
        buf_base = chunk_offset - len(tail)

        h_start = max(0, len(tail) - len(PNG_HEADER) + 1)
        _find_all_in_buffer(buf, PNG_HEADER, h_start, buf_base, header_offsets)

        f_start = max(0, len(tail) - len(PNG_IEND_CHUNK) + 1)
        _find_all_in_buffer(
            buf,
            PNG_IEND_CHUNK,
            f_start,
            buf_base,
            footer_end_offsets,
            offset_adjust=len(PNG_IEND_CHUNK),
        )

        chunk_offset += len(chunk)
        tail = buf[-overlap:] if len(buf) >= overlap else buf

    return header_offsets, footer_end_offsets


class PngGapEngine(RecoveryEngine):
    """Recovery engine that carves bifragmented PNGs across non-PNG gaps."""

    name = "png_gap_carver"

    def __init__(
        self,
        *,
        cluster_size: int | None = None,
        max_gap_bytes: int = DEFAULT_MAX_GAP_BYTES,
        max_span_bytes: int = DEFAULT_MAX_SPAN_BYTES,
        max_candidates: int = DEFAULT_MAX_CANDIDATES,
        max_pairs: int = DEFAULT_MAX_PAIRS,
        chunk_size: int = DEFAULT_SCAN_CHUNK_BYTES,
    ) -> None:
        if cluster_size is not None and cluster_size <= 0:
            raise ValueError(f"cluster_size must be positive, got {cluster_size}")
        if max_pairs <= 0:
            raise ValueError(f"max_pairs must be positive, got {max_pairs}")
        if chunk_size < len(PNG_IEND_CHUNK):
            raise ValueError(f"chunk_size must be >= {len(PNG_IEND_CHUNK)}, got {chunk_size}")

        self._cluster_sizes: tuple[int, ...] = (
            (cluster_size,) if cluster_size is not None else DEFAULT_CLUSTER_SIZES
        )
        self.max_gap_bytes = max_gap_bytes
        self.max_span_bytes = max_span_bytes
        self.max_candidates = max_candidates
        self.max_pairs = max_pairs
        self.chunk_size = chunk_size

    def is_available(self) -> bool:
        return True

    def scan(self, source_path: str, output_dir: str) -> list[RecoveredFileCandidate]:
        out_base = Path(output_dir)
        out_base.mkdir(parents=True, exist_ok=True)
        out_dir = out_base / self.name

        candidates: list[RecoveredFileCandidate] = []
        consumed_footers: set[int] = set()
        pairs_checked = 0

        with open(source_path, "rb") as src:
            header_offsets, footer_end_offsets = _scan_markers(src, self.chunk_size)
            if not header_offsets or not footer_end_offsets:
                return []

            for h_off in header_offsets:
                if pairs_checked >= self.max_pairs:
                    logger.warning(
                        "%s reached max_pairs=%d on %s; stopping early",
                        self.name,
                        self.max_pairs,
                        source_path,
                    )
                    break

                start_idx = bisect.bisect_left(footer_end_offsets, h_off + _MIN_PNG_BYTES)
                for f_idx in range(start_idx, len(footer_end_offsets)):
                    f_off = footer_end_offsets[f_idx]
                    span_len = f_off - h_off
                    if span_len > self.max_span_bytes:
                        break
                    if f_off in consumed_footers:
                        continue
                    if pairs_checked >= self.max_pairs:
                        logger.warning(
                            "%s reached max_pairs=%d on %s; stopping early",
                            self.name,
                            self.max_pairs,
                            source_path,
                        )
                        break

                    pairs_checked += 1

                    src.seek(h_off)
                    span = src.read(span_len)
                    if len(span) != span_len:
                        continue

                    # A whole PNG counts too: PhotoRec only looks at sector starts.
                    contiguous = validate_png_bytes(span)
                    carved: bytes | None = span if contiguous else None
                    used_cluster_size: int | None = None
                    for cs in () if contiguous else self._cluster_sizes:
                        carved = carve_png_bifragment_gap(
                            source_path,
                            h_off,
                            f_off,
                            cluster_size=cs,
                            max_gap_bytes=self.max_gap_bytes,
                            max_span_bytes=self.max_span_bytes,
                            max_candidates=self.max_candidates,
                        )
                        if carved is not None:
                            used_cluster_size = cs
                            break

                    if carved is not None:
                        out_dir.mkdir(parents=True, exist_ok=True)
                        filename = f"png_bgc_{h_off:08x}_{f_off:08x}.png"
                        out_path = out_dir / filename
                        out_path.write_bytes(carved)
                        candidates.append(
                            RecoveredFileCandidate(
                                source_engine=self.name,
                                recovered_path=str(out_path),
                                suggested_name=filename,
                                size_bytes=len(carved),
                                source_offset=h_off,
                                is_fragmented=not contiguous,
                                is_deleted_entry=True,
                                engine_metadata={
                                    "method": "contiguous_png" if contiguous else "bifragment_gap_carving",
                                    "gap_carved": not contiguous,
                                    "header_offset": h_off,
                                    "footer_offset": f_off,
                                    "span_bytes": span_len,
                                    "cluster_size": used_cluster_size,
                                },
                            )
                        )
                        consumed_footers.add(f_off)
                        break

        if not candidates and pairs_checked >= self.max_pairs:
            raise RuntimeError(f"stopped after {self.max_pairs} header/end pairs without searching the rest")
        return candidates
