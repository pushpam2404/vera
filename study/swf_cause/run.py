"""Rebuild the header bytes at the 11 large-image PhotoRec hits and predict swf false hits.

PhotoRec names a file f<sector>.<ext>, so the hit starts at sector * 512.
Rule: src/file_swf.c header_check_swfz (lines 265-266): "ZWS", version 13..50, two trivial length checks.
"""
import json
from pathlib import Path

from app.core.erasure.keystream import keystream_with_algorithm

here = Path(__file__).parent
hits = []
for mib in (1024, 4096):
    for line in (here.parent / "false_hit_size" / f"{mib}.jsonl").read_text().splitlines():
        row = json.loads(line)
        for name, _size in row["candidates"]:
            sector, ext = name[1:].split(".")
            head, _ = keystream_with_algorithm(bytes.fromhex(row["seed_hex"]), int(sector) * 512, 16, algorithm="aes-ctr")
            is_zws = head[:3] == b"ZWS" and 13 <= head[3] <= 50
            assert is_zws == (ext == "swf"), (name, head)
            hits.append({"size_mib": mib, "trial": row["trial"], "file": name, "header_hex": head.hex(), "zws_version": head[3] if is_zws else None})

p = 2**-24 * 38 / 256  # "ZWS" and one of 38 version bytes, per 512-byte sector
res = {
    "hits": hits,
    "swf_seen": sum(h["zws_version"] is not None for h in hits),
    "predicted_large_200_images": p * 100 * (2**30 + 4 * 2**30) / 512,
    "predicted_16mib_11100_images": p * 11100 * 2**24 / 512,
    "predicted_1tb": p * 1e12 / 512,
}
(here / "results.json").write_text(json.dumps(res, indent=1))
for h in hits:
    print(h["file"], h["header_hex"][:16], h["zws_version"])
print({k: v for k, v in res.items() if k != "hits"})
