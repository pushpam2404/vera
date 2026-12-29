"""What random draws alone catch, counted inside the frozen build's sampled check. Usage: run.py MIB"""
import json, random, sys, tempfile
from pathlib import Path
from app.config.constants import VERIFY_POLICY_CAPACITY_AWARE as CAP
from app.core.erasure.verifier import verify_pass
from scripts.experiments.compare_verification import CURVE_CASES, _analytical_detection_prob, _fixture_specs
from scripts.experiments.rev1_baseline import make_interior_2block_survivor_image


class Recorder(random.Random):
    def sample(self, population, k, **kwargs):
        self.drawn = super().sample(population, k, **kwargs)
        return self.drawn


size, out = int(sys.argv[1]) << 20, []
with tempfile.TemporaryDirectory() as td:
    specs = [s for s in _fixture_specs(Path(td), size) if s[0] in CURVE_CASES]
    specs.append(("interior_2block_survivor", lambda: make_interior_2block_survivor_image(f"{td}/interior.img", size_bytes=size)[0]))
    for case, build in specs:
        fix = build()
        n, draws, with_ends = size // fix.block_size, 0, 0
        prefix = "interior" if case.startswith("interior") else case
        with open(fix.image_path, "rb") as f:
            for i in range(200):
                rng = Recorder(f"{prefix}/{size}/{i}")
                r = verify_pass(f, size, "random", block_size=fix.block_size, seed=fix.wipe_seed,
                                expected_algorithm=fix.keystream_algorithm, rng=rng, sampling_policy=CAP)
                draws += bool({x.offset // fix.block_size for x in r.failures} & set(rng.drawn))
                with_ends += not r.ok
        Path(fix.image_path).unlink()
        k = len(rng.drawn)
        out.append(dict(size=size, case=case, k=k, n=n, dirty=fix.dirty_blocks, draws_only=draws, with_ends=with_ends, trials=200,
                        computed=_analytical_detection_prob(n, fix.dirty_blocks, k)))
Path(__file__).with_name(f"{sys.argv[1]}.json").write_text(json.dumps(out, indent=1))
