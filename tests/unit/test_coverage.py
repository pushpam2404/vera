"""Unit tests for statistical coverage bounds (Deliverable C)."""
from __future__ import annotations

import json
import math
import random

import pytest

from app.config.constants import (
    VERIFY_POLICY_CAPACITY_AWARE,
    VERIFY_POLICY_FULL,
    VERIFY_POLICY_LEGACY_CAPPED,
    VERIFY_POLICY_PROPORTIONAL,
    VERIFY_POLICY_TARGET_BOUND,
    VERIFY_SAMPLE_MAX_BLOCKS,
)
from app.core.audit.certificate import CertificateGenerator
from app.core.audit.ledger import AuditLedger
from app.core.audit.signing import CertificateSigner
from app.core.devices.enumerator import disk_image_info, get_backend
from app.core.erasure.coverage import (
    compute_coverage_bound,
    hypergeometric_upper_bound,
    required_samples_for_bound,
)
from app.core.erasure.drive_eraser import run_drive_erase
from app.core.erasure.verifier import resolve_sampling_plan, verify_pass
from app.core.erasure.writer import write_pass
from app.core.reporting.report_builder import build_drive_erase_report

_TEST_KEY = b"test-only-fixed-key-not-for-production"


def test_rule_of_three_benchmark_512_samples():
    """At 512 sampled blocks with 0 hits (large n), 95% upper bound is ~0.58% (~3/512)."""
    bound = compute_coverage_bound(total_blocks=100_000, sampled_blocks=512, hits=0, confidence=0.95)
    binomial_exact = 1.0 - (1.0 - 0.95) ** (1.0 / 512)
    rule_of_three = 3.0 / 512

    assert math.isclose(bound.upper_bound_fraction, binomial_exact, rel_tol=0.02)
    assert math.isclose(bound.upper_bound_fraction, rule_of_three, rel_tol=0.02)
    assert 0.0055 < bound.upper_bound_fraction < 0.0062
    assert "0.6%" in bound.statement
    assert "0 of 512 sampled blocks" in bound.statement
    assert "Blocks not addressable through the host interface were not examined." in bound.statement
    assert not bound.full_verification


def test_full_verification_reports_zero_bound_with_host_caveat():
    bound = compute_coverage_bound(total_blocks=512, sampled_blocks=512, hits=0, confidence=0.95)
    assert bound.upper_bound_fraction == 0.0
    assert bound.upper_bound_blocks == 0
    assert bound.full_verification is True
    assert "upper bound is 0%" in bound.statement
    assert "Blocks not addressable through the host interface were not examined." in bound.statement


def test_zero_sampled_blocks_returns_unity_bound():
    frac, blocks = hypergeometric_upper_bound(total_blocks=1000, sampled_blocks=0, hits=0)
    assert frac == 1.0
    assert blocks == 1000


def test_invalid_inputs_raise_value_error():
    with pytest.raises(ValueError):
        hypergeometric_upper_bound(100, 10, hits=0, confidence=1.0)
    with pytest.raises(ValueError):
        hypergeometric_upper_bound(100, 10, hits=-1)
    with pytest.raises(ValueError):
        hypergeometric_upper_bound(100, 10, hits=11)


def test_verification_result_and_report_and_certificate_surface_coverage(tmp_path, monkeypatch):
    # Prepare 1 MiB image (256 blocks of 4 KiB)
    img_path = tmp_path / "target.img"
    size = 1024 * 1024
    img_path.write_bytes(b"\xAA" * size)

    seed = b"\x05" * 32
    with open(img_path, "r+b") as f:
        algo = write_pass(f, size, "random", chunk_size=64 * 1024, seed=seed)

    # 16 random blocks out of 256, plus the first and last (neither drawn at this rng seed)
    with open(img_path, "rb") as f:
        sampled = verify_pass(
            f,
            size,
            "random",
            block_size=4096,
            seed=seed,
            expected_algorithm=algo,
            rng=random.Random(1),
            verify_fraction=0.0625,  # 16 of 256 blocks
        )
    assert sampled.ok
    assert sampled.total_blocks == 256
    assert sampled.samples_checked == 18
    assert {0, size - 4096} <= set(sampled.offsets_checked)
    assert math.isclose(sampled.sampled_fraction, 18 / 256)
    assert sampled.coverage_upper_bound is not None and sampled.coverage_upper_bound > 0.1
    assert sampled.coverage_statement and "16 sampled blocks" in sampled.coverage_statement
    assert sampled.coverage_statement.endswith("The first and last blocks were also read.")
    assert "Blocks not addressable through the host interface were not examined." in sampled.coverage_statement

    # Full verification (256 of 256 blocks)
    with open(img_path, "rb") as f:
        full = verify_pass(
            f,
            size,
            "random",
            block_size=4096,
            seed=seed,
            expected_algorithm=algo,
            verify_fraction=1.0,
        )
    assert full.ok
    assert full.sampled_fraction == 1.0
    assert full.coverage_upper_bound == 0.0
    assert "upper bound is 0%" in (full.coverage_statement or "")
    assert "Blocks not addressable through the host interface were not examined." in (full.coverage_statement or "")

    # End-to-end drive erase -> report -> certificate
    info = disk_image_info(str(img_path))
    backend = get_backend()
    ledger = AuditLedger(tmp_path / "audit.sqlite3", hmac_key=_TEST_KEY)
    try:
        erase_res = run_drive_erase(
            info,
            backend,
            "single_pass_random",
            ledger,
            simulation_mode=True,
            simulation_scratch_dir=tmp_path / "scratch",
            user_confirmed=True,
            verify_fraction=1.0,
        )
        assert erase_res.ok
        assert erase_res.pass_results[0].sampled_fraction == 1.0
        assert erase_res.pass_results[0].coverage_upper_bound == 0.0

        report = build_drive_erase_report(erase_res, info)
        assert report.summary["passes_detail"][0]["sampled_fraction"] == 1.0
        assert report.summary["passes_detail"][0]["coverage_upper_bound"] == 0.0
        assert report.sections[0].rows[0]["sampled_fraction"] == "100.00%"
        assert report.summary["coverage_statements"]

        monkeypatch.setattr("app.core.audit.signing.get_or_create_secret", lambda k, nbytes=32: b"\x09" * 32)
        monkeypatch.setattr("app.core.audit.signing.used_keystore", lambda: True)
        cert_path = tmp_path / "cert.json"
        cert = CertificateGenerator(ledger, "Op", "Org", signer=CertificateSigner()).generate_json_certificate(
            f"{info.display_name} ({erase_res.device_fingerprint})",
            "Clear",
            cert_path,
        )
        erase_trail = [t for t in cert["certificate"]["audit_trail"] if t["action"] == "drive_erase"]
        assert len(erase_trail) == 1
        pass_cert = erase_trail[0]["passes"][0]
        assert pass_cert["sampled_fraction"] == 1.0
        assert pass_cert["coverage_upper_bound"] == 0.0
        assert pass_cert["sampling_policy"] == VERIFY_POLICY_FULL
        assert pass_cert["target_upper_bound"] == 0.0
        assert "Blocks not addressable through the host interface were not examined." in pass_cert["coverage_statement"]
        assert json.loads(cert_path.read_text()) == cert
    finally:
        ledger.close()


def test_sampled_fraction_records_actual_fraction_across_block_sizes(tmp_path):
    """Verify sampled_fraction captures silent promotion on <=64 MiB and legacy cap at 512 blocks."""
    img_16m = tmp_path / "zero_16m.img"
    size_16m = 16 * 1024 * 1024
    with open(img_16m, "wb") as f:
        f.truncate(size_16m)

    with open(img_16m, "rb") as f:
        default_res = verify_pass(
            f, size_16m, "zero", rng=random.Random(0), sampling_policy=VERIFY_POLICY_LEGACY_CAPPED
        )
        fine_res = verify_pass(
            f, size_16m, "zero", block_size=4096, rng=random.Random(0), sampling_policy=VERIFY_POLICY_LEGACY_CAPPED
        )

    assert default_res.samples_checked == 4
    assert default_res.sampled_fraction == 1.0
    assert fine_res.samples_checked == 40
    assert math.isclose(fine_res.sampled_fraction, 40 * 4096 / size_16m)
    assert fine_res.sampling_policy == VERIFY_POLICY_LEGACY_CAPPED

    img_512m = tmp_path / "zero_512m.img"
    size_512m = 512 * 1024 * 1024
    with open(img_512m, "wb") as f:
        f.truncate(size_512m)

    with open(img_512m, "rb") as f:
        res_512_default = verify_pass(
            f, size_512m, "zero", rng=random.Random(0), sampling_policy=VERIFY_POLICY_LEGACY_CAPPED
        )
        res_512_4k = verify_pass(
            f, size_512m, "zero", block_size=4096, rng=random.Random(0), sampling_policy=VERIFY_POLICY_LEGACY_CAPPED
        )

    assert res_512_default.samples_checked == 16
    assert math.isclose(res_512_default.sampled_fraction, 16 / 128)
    assert res_512_4k.samples_checked == VERIFY_SAMPLE_MAX_BLOCKS
    assert math.isclose(res_512_4k.sampled_fraction, 512 * 4096 / size_512m)


def test_required_samples_for_bound_achieves_stated_bound_at_any_size():
    for total_blocks in (128, 4096, 131_072, 524_288, 244_140_625):
        for target in (0.05, 0.01, 0.005):
            k = required_samples_for_bound(total_blocks, target, confidence=0.95)
            bound = compute_coverage_bound(total_blocks, k, hits=0, confidence=0.95)
            assert bound.upper_bound_fraction <= target
            if k > 1:
                prev_bound = compute_coverage_bound(total_blocks, k - 1, hits=0, confidence=0.95)
                assert prev_bound.upper_bound_fraction > target

    # Only full verification yields a 0.0 upper bound
    assert required_samples_for_bound(4096, 0.0) == 4096
    assert compute_coverage_bound(4096, 4095, hits=0).upper_bound_fraction > 0.0
    assert compute_coverage_bound(4096, 4096, hits=0).upper_bound_fraction == 0.0


def test_capacity_aware_policy_grows_with_capacity_and_surfaces_in_audit(tmp_path):
    sizes_bytes = [
        16 * 1024 * 1024,
        512 * 1024 * 1024,
        2 * 1024 * 1024 * 1024,
        256 * 1024 * 1024 * 1024,
        1000**4,
    ]
    plans = [resolve_sampling_plan(sz, 4096) for sz in sizes_bytes]

    assert all(p.policy == VERIFY_POLICY_CAPACITY_AWARE for p in plans)
    counts = [p.sample_count for p in plans]
    assert counts == sorted(counts)
    assert len(set(counts)) == len(counts)  # strictly grows with capacity
    assert counts[1] > VERIFY_SAMPLE_MAX_BLOCKS
    assert counts[2] > counts[1]
    assert counts[4] > counts[3]

    # Every size satisfies the default stated 5% bound and only full gives 0
    for p in plans:
        b = compute_coverage_bound(p.total_blocks, p.sample_count, hits=0, confidence=0.95)
        assert 0.0 < b.upper_bound_fraction <= 0.05

    # Proportional and target_bound policies remain selectable and reproducible
    prop_2g = resolve_sampling_plan(2 * 1024**3, 4096, sampling_policy=VERIFY_POLICY_PROPORTIONAL)
    assert prop_2g.sample_count == 5243
    tb_16m = resolve_sampling_plan(16 * 1024**2, 4096, sampling_policy=VERIFY_POLICY_TARGET_BOUND, target_upper_bound=0.01)
    assert compute_coverage_bound(tb_16m.total_blocks, tb_16m.sample_count, hits=0).upper_bound_fraction <= 0.01

    # End-to-end verify_pass + drive_erase ledger surfaces sampling_policy & bound
    img_path = tmp_path / "cap_512m.img"
    size_512m = 512 * 1024 * 1024
    with open(img_path, "wb") as f:
        f.truncate(size_512m)

    with open(img_path, "rb") as f:
        res_512 = verify_pass(f, size_512m, "zero", block_size=4096, rng=random.Random(0))
    assert res_512.sampling_policy == VERIFY_POLICY_CAPACITY_AWARE
    assert res_512.samples_checked == 1311 + 2
    assert res_512.target_upper_bound == 0.05
    assert res_512.coverage_upper_bound is not None and res_512.coverage_upper_bound <= 0.005

    # Small image through run_drive_erase records sampling_policy in audit payload
    small_img = tmp_path / "small.img"
    small_img.write_bytes(b"\xAA" * (256 * 1024))
    info = disk_image_info(str(small_img))
    ledger = AuditLedger(tmp_path / "audit.sqlite3", hmac_key=_TEST_KEY)
    try:
        erase_res = run_drive_erase(
            info,
            get_backend(),
            "single_pass_zero",
            ledger,
            simulation_mode=True,
            simulation_scratch_dir=tmp_path / "scratch",
            user_confirmed=True,
        )
        assert erase_res.ok
        entry = ledger.get_entries()[-1]
        assert entry.payload["sampling_policy"] == VERIFY_POLICY_CAPACITY_AWARE
        assert entry.payload["passes"][0]["sampling_policy"] == VERIFY_POLICY_CAPACITY_AWARE
        assert entry.payload["passes"][0]["target_upper_bound"] == 0.05
    finally:
        ledger.close()


def test_coverage_statement_rounds_the_upper_limit_up():
    # 58 of 1,848 chunks (the 7.75 GB stick) bounds the dirty share at 4.924%, not 4.9%.
    assert "at most 5.0% of blocks" in compute_coverage_bound(1848, 58).statement
    # 56,569 of 244,140,625 blocks (1 TB): 0.0053% stays a non-zero limit.
    assert "at most 0.01% of blocks" in compute_coverage_bound(244_140_625, 56_569).statement
