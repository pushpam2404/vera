"""One control: 1% left, compressed data, through the four checks at the three paper sizes."""
import json, tempfile
from pathlib import Path
from scripts.experiments.compare_verification import _evaluate_fixture, _run_sampling_trials
from tests.fixtures.negative_controls import make_compressed_survivor_image
from app.utils.entropy import shannon_entropy

out = []
for mib in (16, 512, 2048):
    with tempfile.TemporaryDirectory() as td:
        fix = make_compressed_survivor_image(f"{td}/c.img", size_bytes=mib * 1024 * 1024)
        with open(fix.image_path, "rb") as f:
            f.seek(-4096, 2); last = shannon_entropy(f.read())
        r = _evaluate_fixture(fix, Path(td))
        out.append({"size_mib": mib, "dirty_blocks": fix.dirty_blocks, "last_block_entropy": round(last, 3), "result": r})
(Path(__file__).parent / "results.json").write_text(json.dumps(out, indent=1, default=str))
for c in out:
    res = c["result"]
    print(c["size_mib"], c["dirty_blocks"], c["last_block_entropy"], {k: v["verdict"] for k, v in res.items() if isinstance(v, dict) and "verdict" in v}, res.keys() if mib < 0 else "")
