import json, shutil, sqlite3, sys, tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common_run8 import run  # noqa: E402  (sets APP_DATA_DIR first)
import app.core.erasure.drive_eraser as drive_eraser  # noqa: E402
from app.core.erasure.keystream import keystream_with_algorithm  # noqa: E402
from tests.fixtures.negative_controls import build_minimal_pdf  # noqa: E402

here = Path(__file__).parent
study = here.parent
out: dict = json.loads((here / "results.json").read_text()) if (here / "results.json").exists() else {}


def save(key, row):
    out[key] = row
    (here / "results.json").write_text(json.dumps(out, indent=1))
    print(key, row["verdict_without_recheck"], "->", row["verdict"], [h["fill_check"] for h in row["photorec_hits"]], flush=True)


def sparse(path: Path, size: int) -> Path:
    with open(path, "wb") as f:
        f.truncate(size)
    return path


with tempfile.TemporaryDirectory(dir=here) as tmp:
    tmp = Path(tmp)
    for mib in (1024, 4096):
        for line in (study / "false_hit_size" / f"{mib}.jsonl").read_text().splitlines():
            rec = json.loads(line)
            if not rec["candidates"]:
                continue
            for policy in (None, "full"):
                if f"A1 {mib}MiB trial{rec['trial']} {policy or 'sampled'}" in out:
                    continue
                img = sparse(tmp / "hit.img", mib << 20)
                row = run(img, bytes.fromhex(rec["seed_hex"]), policy, tmp / "audit.sqlite3")
                row["recorded"] = rec["candidates"]
                save(f"A1 {mib}MiB trial{rec['trial']} {policy or 'sampled'}", row)
                img.unlink()
                shutil.rmtree(study / "run8_data", ignore_errors=True)

    db = sqlite3.connect(f"file:{study / 'hw_rerun' / 'audit.sqlite3'}?mode=ro", uri=True)
    table = db.execute("select name from sqlite_master where type='table' and name like '%audit%'").fetchone()[0]
    cols = [c[1] for c in db.execute(f"pragma table_info({table})")]
    payload_col = next(c for c in cols if c.startswith("payload"))
    seeds = [p["seed_hex"] for (raw,) in db.execute(f"select {payload_col} from {table}")
             for p in json.loads(raw).get("passes", []) if p.get("seed_hex")]
    assert len(set(seeds)) == 1, seeds
    img = sparse(tmp / "h6.img", 7_751_073_792)
    save("A2 H6 full", run(img, bytes.fromhex(seeds[0]), "full", tmp / "audit.sqlite3"))
    img.unlink()
    shutil.rmtree(study / "run8_data", ignore_errors=True)

    size, start = 2 << 30, 360 * (4 << 20) + (1 << 20)
    bmp_len = 16 * 1024
    bmp = (b"BM" + bmp_len.to_bytes(4, "little") + bytes(4) + (54).to_bytes(4, "little") + (40).to_bytes(4, "little")
           + (64).to_bytes(4, "little") + (85).to_bytes(4, "little") + (1).to_bytes(2, "little") + (24).to_bytes(2, "little")
           + bytes(4) + (bmp_len - 54).to_bytes(4, "little") + bytes(16))
    bmp += b"\x41" * (bmp_len - len(bmp))
    seed = b"run8-planted-file-seed-000000001"
    for key, planted, kept in (("A3a planted PDF", build_minimal_pdf(), None), ("A3b BMP half overwritten", bmp, 8 * 1024)):
        kept = kept or len(planted)
        real_write = drive_eraser.write_pass

        def write_skipping(f, total, fill, progress_cb=None, seed=None):
            pos = 0
            while pos < total:
                end = min(pos + (4 << 20), total)
                if pos <= start < end:  # leave the first `kept` bytes of the planted file in place
                    end = start
                    if end == pos:
                        pos = start + kept
                        continue
                f.seek(pos)
                f.write(keystream_with_algorithm(seed, pos, end - pos)[0])
                pos = end
            f.flush()
            return "aes-ctr"

        img = sparse(tmp / "plant.img", size)
        with open(img, "r+b") as f:
            f.seek(start)
            f.write(planted)
        drive_eraser.write_pass = write_skipping
        try:
            row = run(img, seed, None, tmp / "audit.sqlite3")
        finally:
            drive_eraser.write_pass = real_write
        row["sample_read_the_planted_chunk"] = 360 * (4 << 20) in row["offsets_checked"]
        row["planted_offset"] = start
        save(key, row)
        img.unlink()
        shutil.rmtree(study / "run8_data", ignore_errors=True)
