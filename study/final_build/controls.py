"""The 14 controls in three modes. Usage: controls.py MIB"""
import base64, random, sys, zlib
from common import WORK, Results, run
import shutil
from pathlib import Path
import app.core.erasure.drive_eraser as drive_eraser
from scripts.experiments.compare_verification import _fixture_specs
from scripts.experiments.rev1_baseline import make_interior_2block_survivor_image
from tests.fixtures.negative_controls import make_clean_wiped_image, make_compressed_survivor_image

CHUNK, mib = 4 << 20, int(sys.argv[1])
size = mib << 20


def headerless():
    path = str(WORK / "headerless.img")
    fix = make_clean_wiped_image(path, size_bytes=size)
    rng, squeeze, stream = random.Random(1), zlib.compressobj(6), bytearray()
    while len(stream) < 128 * 1024:
        stream += squeeze.compress(base64.b64encode(rng.randbytes(1024 * 1024)))
    with open(path, "r+b") as f:
        f.seek(round(0.7 * (size // CHUNK)) * CHUNK + (1 << 20))
        f.write(bytes(stream[64 * 1024 : 128 * 1024]))
    return fix


drive_eraser.write_pass = lambda *a, **k: "aes-ctr"  # the controls are prebuilt; nothing is written
out = Results(f"controls_{mib}")
for name, build in _fixture_specs(WORK, size) + [
    ("compressed_survivor", lambda: make_compressed_survivor_image(str(WORK / "comp.img"), size_bytes=size)),
    ("interior_2block_survivor", lambda: make_interior_2block_survivor_image(str(WORK / "int.img"), size_bytes=size)[0]),
    ("interior_headerless_64k", headerless),
]:
    if all(f"{name} {m}" in out.rows for m in "SCF"):
        continue
    fix = build()
    for mode in "SCF":
        out.add(f"{name} {mode}", lambda: run(Path(fix.image_path), mode, fix.wipe_seed))
    Path(fix.image_path).unlink()
shutil.rmtree(WORK)
print("DONE")
