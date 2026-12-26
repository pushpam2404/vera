"""PhotoRec hits on random fill. Usage: hits.py old | hits.py new"""
import json, os, shutil, sqlite3, subprocess, sys
from pathlib import Path
from common import HERE, WORK, Results, run
import app.core.erasure.drive_eraser as drive_eraser
from app.core.erasure.keystream import keystream_with_algorithm
from tests.fixtures.negative_controls import build_minimal_pdf

STUDY = HERE.parent
sys.path.insert(0, str(STUDY / "recheck_eof"))
from planted import tail_swf  # noqa: E402


def blank(path, size):
    path.unlink(missing_ok=True)
    with open(path, "wb") as f:
        f.truncate(size)
    return path


def h6_seed():
    db = sqlite3.connect(f"file:{STUDY / 'hw_rerun' / 'audit.sqlite3'}?mode=ro", uri=True)
    table = db.execute("select name from sqlite_master where type='table' and name like '%audit%'").fetchone()[0]
    col = next(c[1] for c in db.execute(f"pragma table_info({table})") if c[1].startswith("payload"))
    (seed,) = {p["seed_hex"] for (raw,) in db.execute(f"select {col} from {table}")
               for p in json.loads(raw).get("passes", []) if p.get("seed_hex")}
    return bytes.fromhex(seed)


def old():
    out, image = Results("hits_old"), WORK / "i.img"
    cases = [("H6", 7_751_073_792, h6_seed())]
    for mib in (1024, 4096):
        for line in (STUDY / "false_hit_size" / f"{mib}.jsonl").read_text().splitlines():
            rec = json.loads(line)
            if rec["candidates"]:
                cases.append((f"{mib} trial{rec['trial']}", mib << 20, bytes.fromhex(rec["seed_hex"])))
    size, start, seed = 2 << 30, 360 * (4 << 20) + (1 << 20), b"run9-planted-file-seed-000000001"
    n = 16 * 1024
    bmp = (b"BM" + n.to_bytes(4, "little") + bytes(4) + (54).to_bytes(4, "little") + (40).to_bytes(4, "little")
           + (64).to_bytes(4, "little") + (85).to_bytes(4, "little") + (1).to_bytes(2, "little") + (24).to_bytes(2, "little")
           + bytes(4) + (n - 54).to_bytes(4, "little") + bytes(16))
    bmp += b"\x41" * (n - len(bmp))
    swf = tail_swf(100 * 1024)
    real_write = drive_eraser.write_pass
    for key, at, data in (("planted SWF at end", size - len(swf), swf), ("planted PDF", start, build_minimal_pdf()),
                          ("planted BMP half overwritten", start, bmp[: 8 * 1024])):
        def write(f, *a, at=at, data=data, **k):
            algorithm = real_write(f, *a, **k)
            f.seek(at)
            f.write(data)
            f.flush()
            return algorithm
        drive_eraser.write_pass = write
        out.add(f"{key} S", lambda: run(blank(image, size), "S", seed))
    drive_eraser.write_pass = real_write
    for name, size, seed in cases:
        for mode in "SC":
            out.add(f"{name} {mode}", lambda: run(blank(image, size), mode, seed))


def new():
    seeds_file = HERE / "seeds.json"
    if not seeds_file.exists():
        seeds_file.write_text(json.dumps([os.urandom(32).hex() for _ in range(100)]))
    out = Results("hits_new")
    dev = subprocess.run(["hdiutil", "attach", "-nomount", f"ram://{9 * 512 * 2048}"], check=True, capture_output=True, text=True).stdout.strip()
    try:
        subprocess.run(["diskutil", "erasevolume", "HFS+", "vera_ram_final", dev], check=True, capture_output=True)
        image = Path("/Volumes/vera_ram_final/i.img")
        for i, seed in enumerate(json.loads(seeds_file.read_text())):
            def make():
                row = run(blank(image, 4 << 30), "S", bytes.fromhex(seed))
                shutil.rmtree(WORK / "data", ignore_errors=True)
                return row
            out.add(f"new {i:03d}", make)
    finally:
        subprocess.run(["hdiutil", "detach", "-force", dev], check=False)


{"old": old, "new": new}[sys.argv[1]]()
shutil.rmtree(WORK)
print("DONE")
