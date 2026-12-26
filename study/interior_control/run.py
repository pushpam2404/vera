"""Table 1 interior row: the two-block interior image through the same four checks, three sizes, rng seed 0."""
import json, tempfile
from pathlib import Path

from scripts.experiments.compare_verification import _evaluate_fixture
from scripts.experiments.rev1_baseline import make_interior_2block_survivor_image

here = Path(__file__).parent
rows = []
for mib in (16, 512, 2048):
    with tempfile.TemporaryDirectory() as tmp:
        work = here / f"{mib}M"
        work.mkdir(exist_ok=True)
        fix, start = make_interior_2block_survivor_image(f"{tmp}/interior.img", size_bytes=mib << 20)
        row = {"size_mib": mib, "start_block": start, "rng_seed": 0, **_evaluate_fixture(fix, work, rng_seed=0)}
        rows.append(row)
        (here / "results.json").write_text(json.dumps(rows, indent=1, default=str))
    print(mib, start, {k: (v.get("verdict"), v.get("failures")) for k, v in row.items() if k.startswith("method") and isinstance(v, dict)})
