"""Zero fill: what the tool reports, and whether PhotoRec finds anything on a zeroed image."""
import base64, random, shutil, zlib
from common import WORK, Results, run
import app.core.erasure.drive_eraser as drive_eraser
from app.core.erasure.keystream import keystream_with_algorithm
from tests.fixtures.negative_controls import build_minimal_pdf

out, image, real_write = Results("zero"), WORK / "i.img", drive_eraser.write_pass
rng, z, stream = random.Random(1), zlib.compressobj(6), bytearray()
while len(stream) < 128 * 1024:
    stream += z.compress(base64.b64encode(rng.randbytes(1 << 20)))


def cell(key, mib, mode, leftover=b"", drop=False):
    size = mib << 20
    at = round(0.7 * (size // (4 << 20))) * (4 << 20) + (1 << 20)

    def write(f, *a, **k):
        algorithm = None if drop else real_write(f, *a, **k)
        if leftover:
            f.seek(at)
            f.write(leftover)
            f.flush()
        return algorithm

    def make():
        with open(image, "wb") as f:
            for pos in range(0, size, 4 << 20):
                f.write(keystream_with_algorithm(b"zero-control-old-content-0000001", pos, 4 << 20)[0])
        drive_eraser.write_pass = write
        return run(image, mode, standard="single_pass_zero")
    out.add(f"{key} {mib} {mode}", make)


for mode in "SCF":
    cell("complete", 2048, mode)
    cell("PDF left", 2048, mode, build_minimal_pdf())
    cell("headerless left", 2048, mode, bytes(stream[64 * 1024 : 128 * 1024]))
    cell("writes dropped", 2048, mode, drop=True)
for mib in (1024, 4096):
    cell("complete", mib, "S")
shutil.rmtree(WORK)
print("DONE")
