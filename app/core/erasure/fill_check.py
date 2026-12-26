"""Compare the bytes behind each PhotoRec hit with the wipe's own final fill.

A hit whose every byte run on the target equals that fill is noise the wipe
itself wrote. One that cannot be compared stays a found file, unless every byte
of the scanned source was already matched with the fill ("covered").

PhotoRec runs can end past the target (a header claiming a larger file). Those
bytes do not exist on it and are ignored: on the 11 recorded false hits PhotoRec
had written zeros there (study/recheck_eof/tail.json).
"""
from __future__ import annotations

import os
import stat

from app.core.erasure.drive_eraser import DriveEraseResult
from app.core.erasure.keystream import keystream_with_algorithm
from app.core.erasure.verifier import VerificationResult
from app.core.recovery.engine_base import RecoveredFileCandidate
from app.utils.logging_setup import get_logger

logger = get_logger(__name__)

_CHUNK = 4 * 1024 * 1024
_ALIGN = 4096  # raw device reads must be sector aligned


def _expected_fill(final: VerificationResult, offset: int, length: int) -> bytes | None:
    if final.verification_mode == "exact" and final.seed_hex and final.keystream_algorithm:
        data, _ = keystream_with_algorithm(
            bytes.fromhex(final.seed_hex), offset, length, algorithm=final.keystream_algorithm
        )
        return data
    if final.verification_mode == "constant" and final.fill_mode in ("zero", "ones"):
        return (b"\x00" if final.fill_mode == "zero" else b"\xff") * length
    return None


def _compare(source, candidate: RecoveredFileCandidate, final: VerificationResult, limit: int | None) -> str:
    """"match" | "mismatch" | "not_compared" for one hit."""
    runs = candidate.engine_metadata.get("byte_runs") or []
    size = candidate.size_bytes
    if not runs or any(o is None or n is None or o < 0 or n <= 0 for o, n in runs):
        return "not_compared"
    if size <= 0 or sum(n for _, n in runs) < size or os.path.getsize(candidate.recovered_path) != size:
        return "not_compared"
    if limit is not None and any(o >= limit for o, _ in runs):
        return "not_compared"

    # The recovered copy must be the bytes at those runs, or the offsets cannot be trusted.
    copy_agrees, remaining = True, size
    with open(candidate.recovered_path, "rb") as recovered:
        for offset, length in runs:
            position, end = offset, offset + length
            if limit is not None:
                end = min(end, limit)
            while position < end:
                count = min(_CHUNK, end - position)
                lead = position % _ALIGN
                source.seek(position - lead)
                data = source.read((lead + count + _ALIGN - 1) // _ALIGN * _ALIGN)[lead : lead + count]
                if len(data) != count:
                    return "not_compared"
                expected = _expected_fill(final, position, count)
                if expected is None:
                    return "not_compared"
                if data != expected:
                    return "mismatch"
                take = min(count, remaining)
                copy_agrees = copy_agrees and recovered.read(take) == data[:take]
                remaining -= take
                position += count
            past_end = offset + length - end
            if past_end:
                recovered.seek(past_end, os.SEEK_CUR)
                remaining -= min(past_end, remaining)
    return "match" if copy_agrees else "not_compared"


def mark_wipe_fill_hits(
    candidates: list[RecoveredFileCandidate], source_path: str, erase_result: DriveEraseResult, wiped_size: int,
    *, every_byte_matched: bool = False,
) -> None:
    """Set `fill_check` on every PhotoRec hit. Call while `source_path` still exists.

    `wiped_size` is the size the wipe covered. Bytes past it are ignored only when
    `source_path` is a regular file of exactly that size; a file of another size
    compares nothing, and a raw device (size not known here) clips nothing.
    """
    for candidate in candidates:
        if candidate.source_engine != "photorec":
            continue
        candidate.fill_check = "covered" if every_byte_matched else "not_compared"
        if not erase_result.pass_results:
            continue
        try:
            info = os.stat(source_path)
            limit = wiped_size if stat.S_ISREG(info.st_mode) else None
            if limit is not None and info.st_size != limit:
                continue
            with open(source_path, "rb") as source:
                result = _compare(source, candidate, erase_result.pass_results[-1], limit)
            if result != "not_compared":
                candidate.fill_check = result
        except Exception as exc:  # noqa: BLE001 - any failure leaves the hit counted
            logger.warning("could not compare %s with the wipe fill: %s", candidate.suggested_name, exc)
