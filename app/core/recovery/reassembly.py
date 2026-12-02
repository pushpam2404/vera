"""Fragmented-file reconstruction from byte runs and Garfinkel-style PNG BGC.

A "byte run" is (offset within source image, length) — both pytsk3 (via
attribute runs) and PhotoRec's DFXML report (<byte_run img_offset len>)
expose recovered files this way when they aren't stored contiguously.

For bifragmented files where only the header offset and footer offset are
known, `carve_png_bifragment_gap()` implements bounded Garfinkel (2007)
bifragment gap carving (BGC) for PNG: it searches cluster-aligned
``(frag1_end, gap_length)`` pairs and returns bytes only when every PNG
chunk CRC-32, chunk sequence through ``IEND``, and ``IDAT`` zlib stream
validate completely.
"""
from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass

PNG_HEADER = b"\x89PNG\r\n\x1a\n"
PNG_FOOTER = b"IEND\xaeB`\x82"
PNG_IEND_CHUNK = b"\x00\x00\x00\x00IEND\xaeB`\x82"

DEFAULT_CLUSTER_SIZE = 4096
DEFAULT_MAX_GAP_BYTES = 16 * 1024 * 1024  # 16 MiB
DEFAULT_MAX_SPAN_BYTES = 32 * 1024 * 1024  # 32 MiB
DEFAULT_MAX_CANDIDATES = 100_000

_MAX_PNG_DIMENSION = 65_536
_MAX_DECOMPRESSED_BYTES = 128 * 1024 * 1024  # 128 MiB guard against zlib bombs
_PNG_SAMPLES_AND_DEPTHS: dict[int, frozenset[int]] = {
    0: frozenset({1, 2, 4, 8, 16}),
    2: frozenset({8, 16}),
    3: frozenset({1, 2, 4, 8}),
    4: frozenset({8, 16}),
    6: frozenset({8, 16}),
}
_MIN_PNG_BYTES = 8 + 25 + 12 + 12  # signature + IHDR + minimal chunk + IEND


@dataclass(frozen=True)
class ByteRun:
    source_offset: int
    length: int


def is_fragmented(byte_runs: list[ByteRun]) -> bool:
    return len(byte_runs) > 1


def find_gaps(byte_runs: list[ByteRun]) -> list[int]:
    """Indices (into byte_runs) where a run doesn't immediately follow the
    previous one in the source image — informational only, we don't attempt
    to guess/fill the missing data in between."""
    gaps = []
    for i in range(1, len(byte_runs)):
        prev = byte_runs[i - 1]
        if byte_runs[i].source_offset != prev.source_offset + prev.length:
            gaps.append(i)
    return gaps


def _is_valid_chunk_type(chunk_type: bytes | memoryview) -> bool:
    if len(chunk_type) != 4:
        return False
    return all((65 <= b <= 90) or (97 <= b <= 122) for b in chunk_type)


def _validate_ihdr(ihdr_data: bytes | memoryview) -> tuple[int, int, int, int, int] | None:
    if len(ihdr_data) != 13:
        return None
    width, height, bit_depth, color_type, compression, filter_method, interlace = struct.unpack(
        ">IIBBBBB", ihdr_data
    )
    if width == 0 or height == 0 or width > _MAX_PNG_DIMENSION or height > _MAX_PNG_DIMENSION:
        return None
    allowed_depths = _PNG_SAMPLES_AND_DEPTHS.get(color_type)
    if allowed_depths is None or bit_depth not in allowed_depths:
        return None
    if compression != 0 or filter_method != 0 or interlace not in (0, 1):
        return None
    return width, height, bit_depth, color_type, interlace


def validate_png_bytes(data: bytes) -> bool:
    """Return True iff `data` is a complete, structurally valid PNG.

    Checks:
    - 8-byte PNG signature at offset 0
    - First chunk is valid 13-byte IHDR
    - Every chunk has an ASCII [A-Za-z]{4} type and a matching CRC-32
    - At least one IDAT chunk is present
    - Final chunk is 0-byte IEND ending at exact len(data)
    - Concatenated IDAT payloads decompress as one complete zlib stream
      (and match expected scanline byte count for non-interlaced images)
    """
    n = len(data)
    if n < _MIN_PNG_BYTES:
        return False
    if data[:8] != PNG_HEADER or data[-12:] != PNG_IEND_CHUNK:
        return False

    mv = memoryview(data)
    pos = 8
    iend_rel = n - 12
    ihdr_info: tuple[int, int, int, int, int] | None = None
    idat_parts: list[bytes] = []

    while pos < iend_rel:
        if pos + 12 > iend_rel:
            return False
        chunk_len = int.from_bytes(mv[pos : pos + 4], "big")
        if chunk_len > 0x7FFFFFFF or pos + 12 + chunk_len > iend_rel:
            return False
        chunk_type = bytes(mv[pos + 4 : pos + 8])
        if not _is_valid_chunk_type(chunk_type):
            return False

        if pos == 8:
            if chunk_type != b"IHDR" or chunk_len != 13:
                return False
            ihdr_info = _validate_ihdr(mv[pos + 8 : pos + 21])
            if ihdr_info is None:
                return False
        elif chunk_type in (b"IHDR", b"IEND"):
            return False

        expected_crc = int.from_bytes(mv[pos + 8 + chunk_len : pos + 12 + chunk_len], "big")
        if (zlib.crc32(mv[pos + 4 : pos + 8 + chunk_len]) & 0xFFFFFFFF) != expected_crc:
            return False

        if chunk_type == b"IDAT":
            idat_parts.append(data[pos + 8 : pos + 8 + chunk_len])

        pos += 12 + chunk_len

    if pos != iend_rel or ihdr_info is None or not idat_parts:
        return False

    width, height, bit_depth, color_type, interlace = ihdr_info
    samples = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[color_type]
    if interlace == 0:
        row_bytes = (width * samples * bit_depth + 7) // 8
        expected_raw_len = height * (1 + row_bytes)
        if expected_raw_len > _MAX_DECOMPRESSED_BYTES:
            return False
        max_len = expected_raw_len
    else:
        expected_raw_len = -1
        max_len = _MAX_DECOMPRESSED_BYTES

    decomp = zlib.decompressobj()
    try:
        raw = decomp.decompress(b"".join(idat_parts), max_length=max_len)
        if decomp.unconsumed_tail:
            return False
        tail = decomp.flush()
    except zlib.error:
        return False

    if not decomp.eof or decomp.unused_data:
        return False
    total_raw_len = len(raw) + len(tail)
    if expected_raw_len >= 0 and total_raw_len != expected_raw_len:
        return False
    return True


def _validate_tail_chunks(mv: memoryview, start_rel: int, iend_rel: int) -> bool:
    """Validate intact chunks from `start_rel` cleanly up to `iend_rel`."""
    pos = start_rel
    while pos < iend_rel:
        if pos + 12 > iend_rel:
            return False
        chunk_type = mv[pos + 4 : pos + 8]
        if not _is_valid_chunk_type(chunk_type):
            return False
        if bytes(chunk_type) in (b"IHDR", b"IEND"):
            return False
        chunk_len = int.from_bytes(mv[pos : pos + 4], "big")
        if chunk_len > 0x7FFFFFFF or pos + 12 + chunk_len > iend_rel:
            return False
        expected_crc = int.from_bytes(mv[pos + 8 + chunk_len : pos + 12 + chunk_len], "big")
        if (zlib.crc32(mv[pos + 4 : pos + 8 + chunk_len]) & 0xFFFFFFFF) != expected_crc:
            return False
        pos += 12 + chunk_len
    return pos == iend_rel


def _first_invalid_chunk_offset(mv: memoryview, iend_rel: int) -> int:
    """Return relative offset of the first PNG chunk that fails parsing or CRC."""
    pos = 8
    while pos < iend_rel:
        if pos + 12 > iend_rel:
            return pos
        chunk_type = mv[pos + 4 : pos + 8]
        if not _is_valid_chunk_type(chunk_type):
            return pos
        chunk_len = int.from_bytes(mv[pos : pos + 4], "big")
        if pos == 8 and (bytes(chunk_type) != b"IHDR" or chunk_len != 13):
            return pos
        if pos > 8 and bytes(chunk_type) in (b"IHDR", b"IEND"):
            return pos
        if chunk_len > 0x7FFFFFFF or pos + 12 + chunk_len > iend_rel:
            return pos
        expected_crc = int.from_bytes(mv[pos + 8 + chunk_len : pos + 12 + chunk_len], "big")
        if (zlib.crc32(mv[pos + 4 : pos + 8 + chunk_len]) & 0xFFFFFFFF) != expected_crc:
            return pos
        pos += 12 + chunk_len
    return pos


def _straddling_chunk_crc_matches(
    mv: memoryview,
    chunk_rel: int,
    chunk_len: int,
    frag1_len: int,
    frag2_rel: int,
    iend_rel: int,
) -> bool:
    """Check CRC-32 of a chunk split between `frag1` (ending at `frag1_len`)
    and `frag2` (starting at `frag2_rel`). Requires `frag1_len >= chunk_rel + 8`."""
    split_in_chunk = frag1_len - chunk_rel
    chunk_end_offset = 12 + chunk_len
    rem_total = chunk_end_offset - split_in_chunk
    if rem_total < 0 or frag2_rel + rem_total > iend_rel:
        return False

    data_end_in_chunk = 8 + chunk_len
    if split_in_chunk <= data_end_in_chunk:
        rem_data = data_end_in_chunk - split_in_chunk
        crc = zlib.crc32(mv[chunk_rel + 4 : frag1_len])
        if rem_data > 0:
            crc = zlib.crc32(mv[frag2_rel : frag2_rel + rem_data], crc)
        crc &= 0xFFFFFFFF
        expected_crc = int.from_bytes(mv[frag2_rel + rem_data : frag2_rel + rem_data + 4], "big")
        return crc == expected_crc

    # Split falls inside the 4-byte CRC itself (1..3 bytes in frag1, rest in frag2).
    crc_in_frag1 = split_in_chunk - data_end_in_chunk
    crc = zlib.crc32(mv[chunk_rel + 4 : chunk_rel + data_end_in_chunk]) & 0xFFFFFFFF
    crc_bytes = bytes(mv[chunk_rel + data_end_in_chunk : frag1_len]) + bytes(
        mv[frag2_rel : frag2_rel + (4 - crc_in_frag1)]
    )
    return crc == int.from_bytes(crc_bytes, "big")


def carve_png_bifragment_gap(
    source_path: str,
    header_offset: int,
    footer_offset: int,
    cluster_size: int = DEFAULT_CLUSTER_SIZE,
    max_gap_bytes: int = DEFAULT_MAX_GAP_BYTES,
    *,
    max_span_bytes: int = DEFAULT_MAX_SPAN_BYTES,
    max_candidates: int = DEFAULT_MAX_CANDIDATES,
) -> bytes | None:
    """Garfinkel-style bifragment gap carving (BGC) for a PNG image.

    Given `header_offset` (offset of the 8-byte PNG signature) and
    `footer_offset` (offset immediately after the 12-byte IEND chunk),
    searches cluster-aligned ``(frag1_end, gap_length)`` pairs where
    ``frag1_end = header_offset + k * cluster_size`` (``k >= 1``) and
    ``gap_length = g * cluster_size`` (``g >= 1``). Returns the reassembled
    PNG bytes if and only if every chunk CRC-32 validates, chunks parse cleanly
    to IEND, and the IDAT zlib stream decompresses validly. Returns None
    otherwise — never returns an unvalidated best guess.

    Search bounds (all enforced strictly):
    - Cluster alignment: ``cluster_size > 0``; fragment-1 end and gap length
      are multiples of ``cluster_size`` relative to ``header_offset``.
    - Byte caps: span ``footer_offset - header_offset <= max_span_bytes``
      (default 32 MiB) and gap length ``<= max_gap_bytes`` (default 16 MiB).
    - Candidate cap: at most ``max_candidates`` (default 100,000) search
      evaluations across tail-chunk probes and CRC validations.
    """
    if cluster_size <= 0:
        raise ValueError(f"cluster_size must be positive, got {cluster_size}")
    if max_gap_bytes < 0:
        raise ValueError(f"max_gap_bytes must be non-negative, got {max_gap_bytes}")
    if max_span_bytes <= 0:
        raise ValueError(f"max_span_bytes must be positive, got {max_span_bytes}")
    if max_candidates <= 0:
        raise ValueError(f"max_candidates must be positive, got {max_candidates}")

    if header_offset < 0 or footer_offset <= header_offset:
        return None
    span_len = footer_offset - header_offset
    if span_len < _MIN_PNG_BYTES or span_len > max_span_bytes:
        return None

    with open(source_path, "rb") as src:
        src.seek(header_offset)
        span = src.read(span_len)
    if len(span) != span_len:
        return None
    if span[:8] != PNG_HEADER or span[-12:] != PNG_IEND_CHUNK:
        return None

    if validate_png_bytes(span):
        return span

    iend_rel = span_len - 12
    mv = memoryview(span)
    bad_pos = _first_invalid_chunk_offset(mv, iend_rel)

    # If IHDR itself is invalid and fits completely inside cluster 0, no
    # cluster-aligned split >= cluster_size can repair it.
    if bad_pos == 8 and cluster_size >= 33:
        return None

    candidates_checked = 0
    first_k = max(1, (bad_pos + cluster_size - 1) // cluster_size)

    # Region A: split falls on bad_pos or inside its 8-byte (length + type) header.
    k = first_k
    while k * cluster_size < bad_pos + 8 and k * cluster_size < iend_rel:
        frag1_len = k * cluster_size
        k += 1
        max_g = min(max_gap_bytes, iend_rel - frag1_len) // cluster_size
        hdr_in_frag1 = frag1_len - bad_pos
        hdr_in_frag2 = 8 - hdr_in_frag1
        for g in range(1, max_g + 1):
            if candidates_checked >= max_candidates:
                return None
            candidates_checked += 1
            gap_len = g * cluster_size
            frag2_rel = frag1_len + gap_len
            if frag2_rel + hdr_in_frag2 > iend_rel:
                break
            hdr_bytes = span[bad_pos:frag1_len] + span[frag2_rel : frag2_rel + hdr_in_frag2]
            chunk_type = hdr_bytes[4:8]
            if not _is_valid_chunk_type(chunk_type):
                continue
            if bad_pos == 8 and chunk_type != b"IHDR":
                continue
            if bad_pos > 8 and chunk_type in (b"IHDR", b"IEND"):
                continue
            chunk_len = int.from_bytes(hdr_bytes[:4], "big")
            if chunk_len > 0x7FFFFFFF:
                continue
            next_chunk_rel = bad_pos + 12 + chunk_len + gap_len
            if next_chunk_rel > iend_rel:
                continue
            if not _validate_tail_chunks(mv, next_chunk_rel, iend_rel):
                continue
            reassembled = span[:frag1_len] + span[frag2_rel:]
            if validate_png_bytes(reassembled):
                return reassembled

    # Region B: frag1_len >= bad_pos + 8, so the chunk's length and type are intact in frag1.
    if bad_pos + 8 > iend_rel:
        return None
    chunk_type = span[bad_pos + 4 : bad_pos + 8]
    if not _is_valid_chunk_type(chunk_type):
        return None
    if bad_pos == 8 and chunk_type != b"IHDR":
        return None
    if bad_pos > 8 and chunk_type in (b"IHDR", b"IEND"):
        return None

    chunk_len = int.from_bytes(span[bad_pos : bad_pos + 4], "big")
    chunk_end_rel = bad_pos + 12 + chunk_len
    if chunk_len > 0x7FFFFFFF or chunk_end_rel > iend_rel - cluster_size:
        return None

    min_frag1_b = ((bad_pos + 8 + cluster_size - 1) // cluster_size) * cluster_size
    max_frag1_b = min(chunk_end_rel - 1, iend_rel - cluster_size)
    if min_frag1_b > max_frag1_b:
        return None

    # next_chunk_rel = chunk_end_rel + gap_len is independent of frag1_len,
    # reducing candidate search from O(C_frag1 * C_gap) to O(C_gap + C_frag1).
    max_g = min(max_gap_bytes, iend_rel - chunk_end_rel) // cluster_size
    matching_gaps: list[int] = []
    for g in range(1, max_g + 1):
        if candidates_checked >= max_candidates:
            return None
        candidates_checked += 1
        gap_len = g * cluster_size
        next_chunk_rel = chunk_end_rel + gap_len
        if next_chunk_rel == iend_rel or _validate_tail_chunks(mv, next_chunk_rel, iend_rel):
            matching_gaps.append(gap_len)

    for gap_len in matching_gaps:
        limit_frag1 = min(max_frag1_b, iend_rel - gap_len)
        for frag1_len in range(min_frag1_b, limit_frag1 + 1, cluster_size):
            if candidates_checked >= max_candidates:
                return None
            candidates_checked += 1
            frag2_rel = frag1_len + gap_len
            if _straddling_chunk_crc_matches(mv, bad_pos, chunk_len, frag1_len, frag2_rel, iend_rel):
                reassembled = span[:frag1_len] + span[frag2_rel:]
                if validate_png_bytes(reassembled):
                    return reassembled

    return None


def carve_bifragment_gap(
    source_path: str,
    gap_offset: int,
    gap_length: int,
    start_sig: bytes,
    end_sig: bytes | None = None,
    *,
    cluster_size: int = 512,
    max_gap_bytes: int = DEFAULT_MAX_GAP_BYTES,
    max_candidates: int = DEFAULT_MAX_CANDIDATES,
) -> bytes | None:
    """Attempt Garfinkel-style bifragment gap carving within a bounded span.

    Only supports PNG (`start_sig == PNG_HEADER` and `end_sig` matching PNG
    IEND) because PNG provides per-chunk CRC-32 validation; returns None for
    unvalidated formats or when `end_sig` is missing/absent. Never returns an
    unvalidated slice or trailing bytes.
    """
    if end_sig is None or gap_offset < 0 or gap_length <= 0:
        return None
    if start_sig != PNG_HEADER or end_sig not in (PNG_FOOTER, PNG_IEND_CHUNK):
        return None

    capped_len = min(gap_length, DEFAULT_MAX_SPAN_BYTES)
    with open(source_path, "rb") as src:
        src.seek(gap_offset)
        span = src.read(capped_len)

    start_rel = span.find(PNG_HEADER)
    if start_rel == -1:
        return None

    # Walk IEND occurrences from the end backwards so an embedded PNG inside a
    # gap does not mask the outer file's IEND at the end of the span.
    footer_positions: list[int] = []
    search_end = len(span)
    while len(footer_positions) < 16:
        idx = span.rfind(end_sig, start_rel + 8, search_end)
        if idx == -1:
            break
        footer_positions.append(idx)
        search_end = idx

    for idx in footer_positions:
        header_offset = gap_offset + start_rel
        footer_offset = gap_offset + idx + len(end_sig)
        carved = carve_png_bifragment_gap(
            source_path,
            header_offset,
            footer_offset,
            cluster_size=cluster_size,
            max_gap_bytes=max_gap_bytes,
            max_candidates=max_candidates,
        )
        if carved is not None:
            return carved

    return None


def reassemble(
    source_path: str,
    byte_runs: list[ByteRun],
    output_path: str,
    attempt_gap_carving: bool = False,
    file_sig: bytes | None = None,
) -> int:
    """Concatenates byte runs from source_path into output_path in order,
    returns total bytes written.

    When `attempt_gap_carving` is True, gap data is only inserted if the
    concatenated runs do not already validate and carving produces a full file
    that passes structural validation (currently PNG only); stray gap bytes
    are never injected.
    """
    chunks: list[bytes] = []
    with open(source_path, "rb") as src:
        for run in byte_runs:
            src.seek(run.source_offset)
            chunks.append(src.read(run.length))

    assembled = b"".join(chunks)

    if attempt_gap_carving and file_sig == PNG_HEADER and len(byte_runs) > 1:
        if not validate_png_bytes(assembled):
            first_off = byte_runs[0].source_offset
            last_end = byte_runs[-1].source_offset + byte_runs[-1].length
            carved = carve_png_bifragment_gap(source_path, first_off, last_end, cluster_size=512)
            if carved is not None:
                assembled = carved

    with open(output_path, "wb") as dst:
        dst.write(assembled)
    return len(assembled)
