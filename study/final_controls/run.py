import base64, json, os, random, shutil, sys, tempfile, zlib
from pathlib import Path

here = Path(__file__).resolve().parent
os.environ["APP_DATA_DIR"] = str(here / "data")
sys.path.insert(0, str(here.parent))
from common_run8 import run  # noqa: E402
import app.core.erasure.drive_eraser as drive_eraser  # noqa: E402
from scripts.experiments.compare_verification import _fixture_specs  # noqa: E402
from scripts.experiments.rev1_baseline import make_interior_2block_survivor_image  # noqa: E402
from tests.fixtures.negative_controls import (NegativeControlFixture, make_clean_wiped_image,  # noqa: E402
                                              make_compressed_survivor_image)

CHUNK = 4 << 20


def make_interior_headerless(path: str, size: int) -> NegativeControlFixture:
    fix = make_clean_wiped_image(path, size_bytes=size)
    chunk = round(0.7 * (size // CHUNK))
    rng, squeeze, stream = random.Random(1), zlib.compressobj(6), bytearray()
    while len(stream) < 128 * 1024:
        stream += squeeze.compress(base64.b64encode(rng.randbytes(1024 * 1024)))
    with open(path, "r+b") as f:
        f.seek(chunk * CHUNK + (1 << 20))
        f.write(bytes(stream[64 * 1024 : 128 * 1024]))
    return fix


def no_write(f, total, fill, progress_cb=None, seed=None):
    return "aes-ctr"


out: dict = json.loads((here / "results.json").read_text()) if (here / "results.json").exists() else {}
drive_eraser.write_pass = no_write
for mib in (512, 2048):
    size = mib << 20
    with tempfile.TemporaryDirectory(dir=here) as tmp:
        tmp = Path(tmp)
        specs = _fixture_specs(tmp, size) + [
            ("compressed_survivor", lambda: make_compressed_survivor_image(str(tmp / "comp.img"), size_bytes=size)),
            ("interior_2block_survivor", lambda: make_interior_2block_survivor_image(str(tmp / "int.img"), size_bytes=size)[0]),
            ("interior_headerless_64k", lambda: make_interior_headerless(str(tmp / "headerless.img"), size)),
        ]
        for name, build in specs:
            if all(f"{mib} {name} {p}" in out for p in ("sampled", "full")):
                continue
            fix = build()
            for label, policy in (("sampled", None), ("full", "full")):
                row = run(Path(fix.image_path), fix.wipe_seed, policy, tmp / "audit.sqlite3")
                if name == "interior_headerless_64k":
                    row["sample_read_the_leftover_chunk"] = round(0.7 * (size // CHUNK)) * CHUNK in row["offsets_checked"]
                out[f"{mib} {name} {label}"] = row
                (here / "results.json").write_text(json.dumps(out, indent=1))
                print(mib, name, label, row["verdict"], flush=True)
                shutil.rmtree(here / "data", ignore_errors=True)
            Path(fix.image_path).unlink()
