"""Re-run Table III sampling trials with independent seeds per fixture.

Seed per trial = Random(f"{case}/{size}/{i}") so fixtures at one size no longer
share offsets; the policy is not in the seed, so 2 GiB legacy stays nested in
capacity_aware. Also counts blocks that actually mismatch the keystream
(full verify) to check fix.dirty_blocks.
"""
import json, random, sys, tempfile
from pathlib import Path
from app.config.constants import VERIFY_POLICY_CAPACITY_AWARE as CAP, VERIFY_POLICY_LEGACY_CAPPED as LEG
from app.core.erasure.verifier import verify_pass
from scripts.experiments.compare_verification import _fixture_specs, CURVE_CASES, DEFAULT_SIZES, _analytical_detection_prob

TRIALS = 200
out = []
for size in DEFAULT_SIZES:
    with tempfile.TemporaryDirectory(dir=str(Path(__file__).parent)) as td:
        for case, builder in _fixture_specs(Path(td), size):
            if case not in CURVE_CASES:
                continue
            fix = builder()
            n = size // fix.block_size
            with open(fix.image_path, "rb") as f:
                full = verify_pass(f, size, "random", block_size=fix.block_size, seed=fix.wipe_seed,
                                   expected_algorithm=fix.keystream_algorithm, verify_fraction=1.0)
                actual_dirty = len(full.failures)
                pols = [CAP] + ([LEG] if size == 2 * 1024**3 else [])
                for pol in pols:
                    hits = 0; k = 0
                    for i in range(TRIALS):
                        r = verify_pass(f, size, "random", block_size=fix.block_size, seed=fix.wipe_seed,
                                        expected_algorithm=fix.keystream_algorithm,
                                        rng=random.Random(f"{case}/{size}/{i}"), sampling_policy=pol)
                        k = r.samples_checked
                        hits += (not r.ok)
                    row = dict(size=size, case=case, policy=pol, k=k, n=n, dirty_nominal=fix.dirty_blocks,
                               dirty_actual=actual_dirty, hits=hits, trials=TRIALS,
                               anal=_analytical_detection_prob(n, fix.dirty_blocks, k),
                               anal_actual=_analytical_detection_prob(n, actual_dirty, k))
                    print(json.dumps(row), flush=True)
                    out.append(row)
            Path(fix.image_path).unlink(missing_ok=True)
Path(__file__).with_name("results.json").write_text(json.dumps(out, indent=1))
