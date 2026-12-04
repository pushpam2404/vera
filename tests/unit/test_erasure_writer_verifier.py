from app.core.erasure.verifier import verify_pass
from app.core.erasure.writer import write_pass


def _roundtrip(tmp_path, fill, size=2 * 1024 * 1024):
    path = tmp_path / "target.bin"
    path.write_bytes(b"\xAA" * size)  # pre-fill with something that is NOT the wipe pattern

    with open(path, "r+b") as f:
        write_pass(f, size, fill, chunk_size=64 * 1024)

    with open(path, "rb") as f:
        result = verify_pass(f, size, fill, block_size=64 * 1024)
    return result


def test_zero_fill_pass_verifies_ok(tmp_path):
    result = _roundtrip(tmp_path, "zero")
    assert result.ok
    assert result.fill_mode == "zero"


def test_ones_fill_pass_verifies_ok(tmp_path):
    result = _roundtrip(tmp_path, "ones")
    assert result.ok


def test_random_fill_pass_verifies_ok(tmp_path):
    result = _roundtrip(tmp_path, "random")
    assert result.ok


def test_verify_detects_unwiped_data(tmp_path):
    path = tmp_path / "target.bin"
    size = 1024 * 1024
    path.write_bytes(b"\xAA" * size)  # never wiped

    with open(path, "rb") as f:
        result = verify_pass(f, size, "zero", block_size=64 * 1024)

    assert not result.ok
    assert len(result.failures) > 0


def test_keystream_verification_rejects_foreign_high_entropy_data(tmp_path):
    """The defect M5 exists to fix: ciphertext must not pass as 'wiped with random data'."""
    import os

    path = tmp_path / "target.bin"
    size = 1024 * 1024
    path.write_bytes(os.urandom(size))

    seed = b"\x01" * 32
    with open(path, "rb") as f:
        result = verify_pass(f, size, "random", seed=seed, block_size=64 * 1024)

    assert not result.ok
    assert result.verification_mode == "exact"


def test_keystream_roundtrip_and_full_verify(tmp_path):
    path = tmp_path / "target.bin"
    size = 512 * 1024
    path.write_bytes(b"\xAA" * size)

    seed = b"\x02" * 32
    with open(path, "r+b") as f:
        algo = write_pass(f, size, "random", chunk_size=64 * 1024, seed=seed)

    with open(path, "rb") as f:
        result = verify_pass(
            f, size, "random", block_size=64 * 1024, seed=seed, expected_algorithm=algo, verify_fraction=1.0
        )

    assert result.ok
    assert result.verification_mode == "exact"
    assert result.seed_hex == seed.hex()
    assert result.samples_checked == size // (64 * 1024)
    assert result.offsets_checked == [i * 64 * 1024 for i in range(size // (64 * 1024))]


def test_sha256_fallback_keystream_is_deterministic_and_mismatched_algo_fails(tmp_path):
    import pytest
    from app.core.erasure.keystream import current_algorithm, keystream_with_algorithm

    seed = b"\x03" * 32
    data_a, algo = keystream_with_algorithm(seed, 100, 4096, algorithm="sha256-ctr")
    data_b, _ = keystream_with_algorithm(seed, 100, 4096, algorithm="sha256-ctr")
    assert algo == "sha256-ctr"
    assert data_a == data_b

    # Verify pass succeeds when expected_algorithm matches sha256-ctr
    path = tmp_path / "sha_target.bin"
    full_data, _ = keystream_with_algorithm(seed, 0, 256 * 1024, algorithm="sha256-ctr")
    path.write_bytes(full_data)
    with open(path, "rb") as f:
        res = verify_pass(
            f, len(full_data), "random", block_size=64 * 1024, seed=seed, expected_algorithm="sha256-ctr"
        )
    assert res.ok
    assert res.keystream_algorithm == "sha256-ctr"

    if current_algorithm() != "aes-ctr":
        pytest.skip("cryptography is not installed; skipping aes-ctr cross-stream mismatch")

    # Data written with sha256-ctr must fail verification when expected_algorithm="aes-ctr"
    with open(path, "rb") as f:
        bad_sha_as_aes = verify_pass(
            f, len(full_data), "random", block_size=64 * 1024, seed=seed, expected_algorithm="aes-ctr"
        )
    assert not bad_sha_as_aes.ok
    assert bad_sha_as_aes.verification_mode == "exact"
    assert len(bad_sha_as_aes.failures) > 0
    assert bad_sha_as_aes.error is None

    # Reverse: data written with aes-ctr must fail verification when expected_algorithm="sha256-ctr"
    aes_path = tmp_path / "aes_target.bin"
    aes_data, aes_algo = keystream_with_algorithm(seed, 0, 256 * 1024, algorithm="aes-ctr")
    assert aes_algo == "aes-ctr"
    aes_path.write_bytes(aes_data)
    with open(aes_path, "rb") as f:
        bad_aes_as_sha = verify_pass(
            f, len(aes_data), "random", block_size=64 * 1024, seed=seed, expected_algorithm="sha256-ctr"
        )
    assert not bad_aes_as_sha.ok
    assert bad_aes_as_sha.verification_mode == "exact"
    assert len(bad_aes_as_sha.failures) > 0
    assert bad_aes_as_sha.error is None


def test_verify_pass_reports_unavailable_when_expected_algorithm_missing(tmp_path, monkeypatch):
    """Wipe written with aes-ctr on a machine without cryptography must fail as
    verification unavailable, never as a failed wipe (failures=[])."""
    import builtins
    from app.core.erasure.keystream import keystream_with_algorithm

    seed = b"\x04" * 32
    aes_data, _ = keystream_with_algorithm(seed, 0, 128 * 1024, algorithm="sha256-ctr")
    path = tmp_path / "target.bin"
    path.write_bytes(aes_data)

    real_import = builtins.__import__

    def no_cryptography(name, *args, **kwargs):
        if name == "cryptography" or name.startswith("cryptography."):
            raise ImportError("cryptography intentionally unavailable")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", no_cryptography)
    with open(path, "rb") as f:
        res = verify_pass(
            f, len(aes_data), "random", block_size=64 * 1024, seed=seed, expected_algorithm="aes-ctr"
        )

    assert not res.ok
    assert res.verification_mode == "unavailable"
    assert res.samples_checked == 0
    assert res.sampled_fraction == 0.0
    assert res.failures == []
    assert res.keystream_algorithm == "aes-ctr"
    assert res.error == "verification unavailable: wipe used aes-ctr, this machine has sha256-ctr"


def test_exact_and_constant_modes_skip_entropy_unless_opted_in(tmp_path, monkeypatch):
    """Finding 2: shannon_entropy is only called in entropy mode or when compute_entropy=True."""
    import app.core.erasure.verifier as verifier_mod
    from app.core.erasure.keystream import keystream_with_algorithm

    calls = 0
    real_entropy = verifier_mod.shannon_entropy

    def counting_entropy(data: bytes) -> float:
        nonlocal calls
        calls += 1
        return real_entropy(data)

    monkeypatch.setattr(verifier_mod, "shannon_entropy", counting_entropy)

    size = 64 * 1024
    seed = b"\x05" * 32
    zero_path = tmp_path / "zero.bin"
    zero_path.write_bytes(b"\x00" * size)
    rand_path = tmp_path / "rand.bin"
    rand_bytes, algo = keystream_with_algorithm(seed, 0, size)
    rand_path.write_bytes(rand_bytes)

    with open(zero_path, "rb") as f:
        res_zero = verify_pass(f, size, "zero", block_size=4096, verify_fraction=1.0)
    assert res_zero.ok and calls == 0

    with open(rand_path, "rb") as f:
        res_exact = verify_pass(
            f, size, "random", block_size=4096, seed=seed, expected_algorithm=algo, verify_fraction=1.0
        )
    assert res_exact.ok and calls == 0

    # Entropy mode computes shannon_entropy once per block (not twice)
    with open(rand_path, "rb") as f:
        res_ent = verify_pass(f, size, "random", block_size=4096, seed=None, verify_fraction=1.0)
    assert res_ent.ok and calls == 16

    # Opt-in diagnostic compute_entropy=True records entropy on failed blocks
    calls = 0
    bad_path = tmp_path / "bad.bin"
    bad_path.write_bytes(b"\xAA" * size)
    with open(bad_path, "rb") as f:
        res_fail_default = verify_pass(f, size, "zero", block_size=4096, verify_fraction=1.0)
        assert not res_fail_default.ok and calls == 0
        assert res_fail_default.failures[0].entropy is None

        res_fail_optin = verify_pass(
            f, size, "zero", block_size=4096, verify_fraction=1.0, compute_entropy=True
        )
        assert not res_fail_optin.ok and calls == 16
        assert res_fail_optin.failures[0].entropy == 0.0


def test_verify_pass_reports_increasing_progress_counts(tmp_path):
    path = tmp_path / "progress.bin"
    size = 512 * 1024
    path.write_bytes(b"\x00" * size)

    updates: list[tuple[int, int]] = []
    with open(path, "rb") as f:
        res_with_cb = verify_pass(
            f,
            size,
            "zero",
            block_size=64 * 1024,
            verify_fraction=1.0,
            progress_cb=lambda checked, total: updates.append((checked, total)),
        )
    with open(path, "rb") as f:
        res_without_cb = verify_pass(f, size, "zero", block_size=64 * 1024, verify_fraction=1.0)

    assert res_with_cb == res_without_cb
    assert len(updates) == 8
    assert [u[0] for u in updates] == list(range(1, 9))
    assert all(u[1] == 8 for u in updates)


def test_verify_pass_throttles_progress_on_small_blocks(tmp_path):
    path = tmp_path / "throttled.bin"
    size = 8 * 1024 * 1024
    with open(path, "wb") as f:
        f.truncate(size)

    updates: list[tuple[int, int]] = []
    with open(path, "rb") as f:
        res = verify_pass(
            f,
            size,
            "zero",
            block_size=4096,
            verify_fraction=1.0,
            progress_cb=lambda checked, total: updates.append((checked, total)),
        )

    assert res.ok
    assert res.samples_checked == 2048
    # Throttled to ~1 update per 4 MiB chunk rather than 2048 calls.
    assert 2 <= len(updates) <= 4
    checked_counts = [u[0] for u in updates]
    assert checked_counts == sorted(checked_counts)
    assert len(set(checked_counts)) == len(checked_counts)
    assert updates[-1] == (2048, 2048)
