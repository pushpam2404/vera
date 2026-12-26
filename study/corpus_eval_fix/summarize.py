import json
from pathlib import Path
here = Path(__file__).parent
for name in ("../corpus_eval", "brew", "libjpeg", "nojpeg"):
    d = json.loads((here / name / "results.json").read_text())
    print("==", name, d["environment"]["photorec_binary"].split("vera/")[-1])
    imgs = d["images"].values() if isinstance(d["images"], dict) else d["images"]
    for im in imgs:
        p = im["recovery"]["per_engine"]["photorec"]
        cells = []
        for k in ("overall", "contiguous", "fragmented"):
            c = p.get(k) or {}
            cells.append(f"{k[:5]} " + ",".join(f"{a}={c[a].get('hits')}/{c[a].get('total')}" for a in c if isinstance(c[a], dict) and "hits" in c[a]))
        w = im["wipe_check"]["wiped"]
        print(" ", im["provenance"]["image_filename"][:22], " | ".join(cells), "wiped:", "".join(v.get("verdict","?")[0] for v in w.values() if isinstance(v, dict)))
