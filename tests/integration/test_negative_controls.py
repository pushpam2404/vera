"""Integration tests for negative-control images (Deliverable B).

Each test builds a known incomplete/faked wipe fixture and asserts where
sampled entropy checking, exact keystream verification, and recovery scanning
disagree.
"""
from __future__ import annotations

import hashlib
import random
from pathlib import Path

import pytest

from app.config.constants import VERIFY_POLICY_LEGACY_CAPPED
from app.core.audit.ledger import AuditLedger
from app.core.erasure.verifier import verify_pass
from app.core.recovery.photorec_engine import PhotoRecEngine
from app.core.recovery.scan_service import run_recovery_scan
from app.core.recovery.tsk_engine import TskEngine
from tests.fixtures.negative_controls import (
    make_clean_wiped_image,
    make_encrypted_residue_image,
    make_metadata_only_survivor_image,
    make_partial_wipe_image,
    make_tail_only_survivor_image,
)

_TEST_KEY = b"test-only-fixed-key-not-for-production"

pytestmark = pytest.mark.skipif(
    not (TskEngine().is_available() and PhotoRecEngine().is_available()),
    reason="pytsk3 and photorec are required for negative-control tests",
)


def _sha256_file(path: str) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def test_encrypted_residue_fools_entropy_but_fails_exact_keystream(tmp_path: Path) -> None:
    """Case 1: Foreign AES-CTR ciphertext passes sampled entropy (~8.0 bits/byte)
    while exact keystream comparison rejects it immediately; recovery engines find 0."""
    fix = make_encrypted_residue_image(str(tmp_path / "encrypted.img"))

    with open(fix.image_path, "rb") as f:
        entropy_res = verify_pass(
            f,
            fix.size_bytes,
            "random",
            block_size=fix.block_size,
            seed=None,
            rng=random.Random(0),
        )
        exact_res = verify_pass(
            f,
            fix.size_bytes,
            "random",
            block_size=fix.block_size,
            seed=fix.wipe_seed,
            expected_algorithm=fix.keystream_algorithm,
            rng=random.Random(0),
        )

    ledger = AuditLedger(tmp_path / "audit.sqlite3", hmac_key=_TEST_KEY)
    try:
        scan = run_recovery_scan(fix.image_path, str(tmp_path / "scan"), ledger)
    finally:
        ledger.close()

    assert entropy_res.verification_mode == "entropy"
    assert entropy_res.ok is True  # False negative: ciphertext looks like a random wipe

    assert exact_res.verification_mode == "exact"
    assert exact_res.ok is False
    assert len(exact_res.failures) == exact_res.samples_checked

    assert scan.check_performed is True
    assert scan.file_candidates == []
    assert scan.erase_verdict == "clean"


@pytest.mark.parametrize("fraction", [0.50, 0.10, 0.01, 0.001])
def test_partial_wipe_detection_across_surviving_fractions(tmp_path: Path, fraction: float) -> None:
    """Case 2: Partial wipe leaving planted PDF in tail at 50%, 10%, 1%, 0.1%.

    PhotoRec carves the surviving PDF at every fraction down to 0.1%, pytsk3 sees
    no filesystem (header wiped), and full exact verification catches every block.
    """
    fix = make_partial_wipe_image(str(tmp_path / f"partial_{fraction}.img"), surviving_fraction=fraction)

    with open(fix.image_path, "rb") as f:
        full_exact = verify_pass(
            f,
            fix.size_bytes,
            "random",
            block_size=fix.block_size,
            seed=fix.wipe_seed,
            expected_algorithm=fix.keystream_algorithm,
            verify_fraction=1.0,
        )

    ledger = AuditLedger(tmp_path / "audit.sqlite3", hmac_key=_TEST_KEY)
    try:
        scan = run_recovery_scan(fix.image_path, str(tmp_path / "scan"), ledger)
    finally:
        ledger.close()

    assert full_exact.ok is False
    assert len(full_exact.failures) == fix.dirty_blocks

    runs = {r.name: r for r in scan.engine_runs}
    assert runs["pytsk3"].status == "ran" and runs["pytsk3"].candidates_found == 0
    assert runs["photorec"].status == "ran" and runs["photorec"].candidates_found >= 1
    assert any(_sha256_file(c.recovered_path) == fix.planted_sha256 for c in scan.candidates)


def _sampled_misses(f, fix, trials: int = 50, **kwargs) -> int:
    return sum(
        verify_pass(
            f,
            fix.size_bytes,
            "random",
            block_size=fix.block_size,
            seed=fix.wipe_seed,
            expected_algorithm=fix.keystream_algorithm,
            rng=random.Random(seed_idx),
            **kwargs,
        ).ok
        for seed_idx in range(trials)
    )


def test_tail_only_survivor_escapes_random_draws_but_not_the_fixed_end_reads(
    tmp_path: Path,
) -> None:
    """Case 3: Only the last 2 blocks (8 KiB of 16 MiB) are unwiped; random draws
    alone miss it in >90% of trials, while the fixed last-block read, PhotoRec and full verify catch it."""
    fix = make_tail_only_survivor_image(str(tmp_path / "tail_only.img"), tail_blocks=2)

    with open(fix.image_path, "rb") as f:
        random_only_misses = _sampled_misses(f, fix, sampling_policy=VERIFY_POLICY_LEGACY_CAPPED)
        misses = _sampled_misses(f, fix)

        full_exact = verify_pass(
            f,
            fix.size_bytes,
            "random",
            block_size=fix.block_size,
            seed=fix.wipe_seed,
            expected_algorithm=fix.keystream_algorithm,
            verify_fraction=1.0,
        )

    ledger = AuditLedger(tmp_path / "audit.sqlite3", hmac_key=_TEST_KEY)
    try:
        scan = run_recovery_scan(fix.image_path, str(tmp_path / "scan"), ledger)
    finally:
        ledger.close()

    assert random_only_misses >= 45  # ~98% expected miss rate for 40 samples on 2/4096 dirty blocks
    assert misses == 0
    assert full_exact.ok is False
    assert len(full_exact.failures) == 2

    runs = {r.name: r for r in scan.engine_runs}
    assert runs["photorec"].candidates_found >= 1
    assert any(_sha256_file(c.recovered_path) == fix.planted_sha256 for c in scan.candidates)


def test_metadata_only_survivor_listed_by_pytsk3_while_carving_finds_zero(tmp_path: Path) -> None:
    """Case 4: Data clusters wiped; FAT16 boot/FAT/root metadata left intact.

    pytsk3 lists the deleted filename (with wiped bytes inside), PhotoRec carves
    nothing, random draws alone usually miss the 48 KiB header, and the fixed
    first-block read always catches it.
    """
    fix = make_metadata_only_survivor_image(str(tmp_path / "metadata_only.img"))

    with open(fix.image_path, "rb") as f:
        random_only_misses = _sampled_misses(f, fix, sampling_policy=VERIFY_POLICY_LEGACY_CAPPED)
        misses = _sampled_misses(f, fix)
        full_exact = verify_pass(
            f,
            fix.size_bytes,
            "random",
            block_size=fix.block_size,
            seed=fix.wipe_seed,
            expected_algorithm=fix.keystream_algorithm,
            verify_fraction=1.0,
        )

    ledger = AuditLedger(tmp_path / "audit.sqlite3", hmac_key=_TEST_KEY)
    try:
        scan = run_recovery_scan(fix.image_path, str(tmp_path / "scan"), ledger)
    finally:
        ledger.close()

    assert random_only_misses >= 35  # ~88% expected miss rate for 40 samples on 13/4096 blocks
    assert misses == 0
    assert full_exact.ok is False
    assert len(full_exact.failures) == fix.dirty_blocks

    runs = {r.name: r for r in scan.engine_runs}
    assert runs["pytsk3"].status == "ran" and runs["pytsk3"].candidates_found >= 1
    assert runs["photorec"].status == "ran" and runs["photorec"].candidates_found == 0
    # Content bytes are wiped keystream, so recovered SHA-256 does NOT match original PDF.
    assert all(c.sha256 != fix.planted_sha256 for c in scan.candidates)


def test_clean_wiped_control_passes_all_three_methods(tmp_path: Path) -> None:
    fix = make_clean_wiped_image(str(tmp_path / "clean.img"))

    with open(fix.image_path, "rb") as f:
        m1 = verify_pass(f, fix.size_bytes, "random", block_size=fix.block_size, seed=None, rng=random.Random(0))
        m2 = verify_pass(
            f,
            fix.size_bytes,
            "random",
            block_size=fix.block_size,
            seed=fix.wipe_seed,
            expected_algorithm=fix.keystream_algorithm,
            verify_fraction=1.0,
        )

    ledger = AuditLedger(tmp_path / "audit.sqlite3", hmac_key=_TEST_KEY)
    try:
        scan = run_recovery_scan(fix.image_path, str(tmp_path / "scan"), ledger)
    finally:
        ledger.close()

    assert m1.ok is True
    assert m2.ok is True and m2.coverage_upper_bound == 0.0
    assert scan.check_performed is True
    assert scan.file_candidates == []
    assert scan.erase_verdict == "clean"
