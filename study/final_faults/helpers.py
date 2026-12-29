"""Shared by the faults built from the two plain-words answers."""
import io, os, shutil, sys, tempfile
from pathlib import Path

MIB = 1 << 20


def photo():
    from PIL import Image
    out = io.BytesIO()
    Image.effect_mandelbrot((1200, 900), (-2.2, -1.3, 0.9, 1.3), 90).convert("RGB").save(out, "JPEG", quality=92)
    return out.getvalue()


def old_disk(ctx, path=None):
    """A disk in use: an old photo at the start of every 4 MiB."""
    chunk = photo().ljust(ctx.CHUNK, b"\0")
    with open(path or ctx.image, "wb") as f:
        for _ in range(ctx.SIZE // ctx.CHUNK):
            f.write(chunk)
    return chunk


def read(path, offset, length):
    with open(path, "rb") as f:
        f.seek(offset)
        return f.read(length)


def put(path, offset, data):
    with open(path, "r+b") as f:
        f.seek(offset)
        f.write(data)


class Drive:
    """The target's open handle during the wipe. `write` and `read` take the place of the real calls when given."""

    def __init__(self, f, write=None, read=None):
        self._f = f
        if write:
            self.write = lambda data: write(f, data)
        if read:
            self.read = lambda n=-1: read(f, n)

    def __getattr__(self, name):
        return getattr(self._f, name)


def failing_writes(write):
    """Send the wipe's writes through `write(real_file, data)`."""
    import app.core.erasure.drive_eraser as de
    real = de.write_pass
    de.write_pass = lambda f, *a, **k: real(Drive(f, write=write), *a, **k)


def swallow(offset, length, count):
    """A write function for a drive that reports success but stores nothing in one range."""
    def write(f, data):
        data, at = memoryview(data), f.tell()
        a, b = max(at, offset), min(at + len(data), offset + length)
        if a >= b:
            return f.write(data)
        f.write(data[: a - at])
        f.seek(b)
        f.write(data[b - at:])
        count()
        return len(data)
    return write


def without_photorec(ctx):
    """PATH as it is after PhotoRec was removed: every other program stays."""
    names, path = ("photorec", "photorec_win"), []
    for d in os.environ["PATH"].split(os.pathsep):
        if not any(os.path.lexists(os.path.join(d, n)) for n in names):
            path.append(d)
            continue
        shadow = Path(tempfile.mkdtemp(dir=ctx.work))
        for entry in Path(d).iterdir():
            if entry.name not in names:
                (shadow / entry.name).symlink_to(entry)
        path.append(str(shadow))
    os.environ["PATH"] = os.pathsep.join(path)
    return shutil.which("photorec") is None


# A stand-in PhotoRec that "finds" one file in the source, without or with changes to it.
FINDER = """#!{python}
import sys
from pathlib import Path
source = sys.argv[sys.argv.index("/cmd") + 1]
out = Path(sys.argv[sys.argv.index("/d") + 1] + "recup_dir.1")
out.mkdir(parents=True)
with open(source, "rb") as f:
    f.seek({offset})
    data = f.read({length})
data += {extra!r}
(out / "f1.jpg").write_bytes(data)
run = '<byte_runs><byte_run offset="0" img_offset="{offset}" len="{run}"/></byte_runs>' if {run} else ""
(out / "report.xml").write_text("<dfxml><fileobject><filename>f1.jpg</filename><filesize>%d</filesize>%s</fileobject></dfxml>" % (len(data), run))
Path({marker!r}).write_bytes(data)
"""


def finder(ctx, offset, length, extra=b"", run=0):
    ctx.marker = ctx.work / "found.bin"
    ctx.stub("photorec", FINDER.format(python=sys.executable, offset=offset, length=length, extra=extra, run=run, marker=str(ctx.marker)))
