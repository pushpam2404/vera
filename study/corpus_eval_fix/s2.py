import json
from pathlib import Path
here = Path(__file__).parent
for name in ("brew", "libjpeg"):
    d = json.loads((here / name / "results.json").read_text())
    imgs = d["images"].values() if isinstance(d["images"], dict) else d["images"]
    for im in imgs:
        u = im["wipe_check"]["unwiped"]
        gain = [m for m in im["recovery"]["matched_candidates"] if m.get("engine") == "png_gap_carver" and m.get("tier") in ("exact", "complete")]
        big = [(m.get("size_bytes"), m.get("ground_truth_size") or m.get("gt_size")) for m in im["recovery"]["matched_candidates"] if m.get("tier") == "complete"]
        print(name, im["provenance"]["image_filename"][:8], "".join(v.get("verdict","?")[0] for v in u.values() if isinstance(v, dict)), "png", len(gain), "complete-extra", big[:6])
    print(list(imgs)[0]["recovery"]["matched_candidates"][0].keys())
