"""Regenerate the 2026-12-03 wiped images (old sih149-* seed) and run bulk_extractor on them."""
import json, subprocess, tempfile
from pathlib import Path
from app.core.erasure.keystream import keystream_blocks

SEED = b"sih149-experiment-wipe-seed-0001"
out = Path(__file__).parent
res = {"seed": SEED.decode(), "runs": []}
for mib in (16, 512, 2048):
    with tempfile.TemporaryDirectory() as tmp:
        img = Path(tmp) / "wiped.img"
        with img.open("wb") as f:
            for off in range(0, mib << 20, 4 << 20):
                f.write(keystream_blocks(SEED, off, 4 << 20))
        d = out / f"{mib}M"
        cmd = ["bulk_extractor", "-o", str(d), str(img)]
        subprocess.run(cmd, check=True, capture_output=True)
    files = sorted(p.name for p in d.glob("*.txt") if p.stat().st_size and p.name != "report.xml")
    res["runs"].append({"mib": mib, "command": " ".join(cmd), "non_empty_files": files})
    print(mib, files)
(out / "results.json").write_text(json.dumps(res, indent=1))
