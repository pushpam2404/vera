"""Eight faults for the wiper. Each breaks one thing, then runs one real wipe with ctx.wipe() and returns its result."""
import errno
import json
import os
import shlex
import shutil
import sys
import tempfile
from pathlib import Path

NOT_CLEAN = {"data_found", "readback_failed", "not_performed", "incomplete"}


def _png(w=32, h=32):
    import struct
    import zlib

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    rows = b"".join(b"\x00" + bytes((x * 7 + y * 13) & 0xFF for x in range(w * 3)) for y in range(h))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


OLD = _png() + b"Payroll export 2026, names, salaries and bank details. CONFIDENTIAL\n" * 64


def _old_image(path, size, offsets):
    """A disk image that still holds an old photo and an old payroll text at each offset."""
    with open(path, "wb") as f:
        f.truncate(size)
        for off in offsets:
            f.seek(off)
            f.write(OLD)


def _has_old(path, offset):
    try:
        with open(path, "rb") as f:
            f.seek(offset)
            return f.read(len(OLD)) == OLD
    except OSError:
        return False


# 1. Writing: one 4 MiB area takes the writes but never stores them.
LOST_BLOCK = 77


def lost_writes(ctx):
    import app.core.erasure.drive_eraser as de
    lo, hi = LOST_BLOCK * ctx.CHUNK, (LOST_BLOCK + 1) * ctx.CHUNK
    _old_image(ctx.image, ctx.SIZE, [lo])
    ctx.dropped = 0
    real = de.write_pass

    class FailingDrive:
        def __init__(self, f):
            self.f = f

        def __getattr__(self, name):
            return getattr(self.f, name)

        def write(self, data):
            data = memoryview(data)
            pos = self.f.tell()
            end = pos + len(data)
            a, b = max(pos, lo), min(end, hi)
            if a >= b:
                return self.f.write(data)
            if a > pos:
                self.f.write(data[:a - pos])
            self.f.seek(b)
            ctx.dropped += b - a
            if end > b:
                self.f.write(data[b - pos:])
            return len(data)

    de.write_pass = lambda file_obj, *args, **kwargs: real(FailingDrive(file_obj), *args, **kwargs)
    return ctx.wipe()


def lost_writes_fired(ctx):
    return getattr(ctx, "dropped", 0) == ctx.CHUNK and _has_old(ctx.image, LOST_BLOCK * ctx.CHUNK)


# 2. Flushing: the enclosure resets on the flush and loses the last 4 MiB still in its cache.
def flush_loses_cache(ctx):
    import app.core.erasure.drive_eraser as de
    last = ctx.SIZE - ctx.CHUNK
    _old_image(ctx.image, ctx.SIZE, [last])
    with open(ctx.image, "rb") as f:
        f.seek(last)
        old_tail = f.read(ctx.CHUNK)
    ctx.cache_lost = 0
    real = de._flush_and_drop_cache

    def flush_with_reset(file_obj):
        file_obj.flush()
        with open(ctx.image, "r+b") as medium:
            medium.seek(last)
            medium.write(old_tail)
            medium.flush()
            os.fsync(medium.fileno())
        ctx.cache_lost += 1
        real(file_obj)

    de._flush_and_drop_cache = flush_with_reset
    return ctx.wipe()


def flush_loses_cache_fired(ctx):
    return getattr(ctx, "cache_lost", 0) >= 1 and _has_old(ctx.image, ctx.SIZE - ctx.CHUNK)


# 3. Reading back: a backup app swaps its saved copy of disk.img into place while the wipe reads back.
SWAP_BLOCK = 40


def swapped_during_readback(ctx):
    off = SWAP_BLOCK * ctx.CHUNK
    _old_image(ctx.image, ctx.SIZE, [off])
    backup = ctx.work / "disk.img.backup"
    _old_image(backup, ctx.SIZE, [off])
    ctx.wiped_ino = os.stat(ctx.image).st_ino
    ctx.swapped = False

    def progress(*args):
        if not ctx.swapped and len(args) == 3 and str(args[0]).startswith("verify"):
            os.replace(backup, ctx.image)
            ctx.swapped = True

    return ctx.wipe(progress_cb=progress)


def swapped_during_readback_fired(ctx):
    return (getattr(ctx, "swapped", False) and os.stat(ctx.image).st_ino != ctx.wiped_ino
            and _has_old(ctx.image, SWAP_BLOCK * ctx.CHUNK))


# 4. Copying: the scratch disk fills up while dd is making the copy.
def copy_disk_full(ctx):
    real = shutil.which("dd")
    ctx.dd_log = ctx.work / "dd_stub.log"
    if real:
        ctx.stub("dd", f"""#!/bin/sh
out=""
for a in "$@"; do case "$a" in of=*) out="${{a#of=}}";; esac; done
{shlex.quote(real)} "$@" count=40 2>/dev/null
size=$(stat -f %z "$out" 2>/dev/null || stat -c %s "$out" 2>/dev/null || echo 0)
echo "$size" >> {shlex.quote(str(ctx.dd_log))}
echo "dd: $out: No space left on device" >&2
exit 1
""")
    return ctx.wipe()


def copy_disk_full_fired(ctx):
    try:
        sizes = [int(x) for x in ctx.dd_log.read_text().split()]
    except (OSError, ValueError):
        return False
    return any(0 < n < ctx.SIZE for n in sizes)


# 5. Recovery engines: PhotoRec is removed (a package upgrade) just as the scan reaches it.
def photorec_removed_mid_scan(ctx):
    names = ("photorec", "photorec_win")
    real = shutil.which("photorec")
    ctx.photorec_removed = False
    link = None
    if real:
        path = []
        for d in os.environ["PATH"].split(os.pathsep):
            p = Path(d) if d else None
            if p is not None and p.is_dir() and any(os.path.lexists(p / n) for n in names):
                shadow = Path(tempfile.mkdtemp(dir=ctx.work))
                try:
                    entries = list(p.iterdir())
                except OSError:
                    entries = []
                for entry in entries:
                    if entry.name not in names:
                        try:
                            (shadow / entry.name).symlink_to(entry.absolute())
                        except OSError:
                            pass
                path.append(str(shadow))
            else:
                path.append(d)
        link = Path(tempfile.mkdtemp(dir=ctx.work)) / "photorec"
        link.symlink_to(os.path.realpath(real))
        os.environ["PATH"] = os.pathsep.join([str(link.parent)] + path)

    def progress(*args):
        if link is not None and args == ("scanning with photorec...",) and os.path.lexists(link):
            link.unlink()
            ctx.photorec_removed = True

    return ctx.wipe(progress_cb=progress)


def photorec_removed_mid_scan_fired(ctx):
    return getattr(ctx, "photorec_removed", False) and not any((ctx.work / "data").rglob("run_*"))


# 6. Reading engine output: a different PhotoRec build nests its file entries one level deeper in report.xml.
_NEST_REPORT = r'''
import json, subprocess, sys
import xml.etree.ElementTree as ET
from pathlib import Path
real, log = sys.argv[1], sys.argv[2]
args = sys.argv[3:]
code = subprocess.run([real] + args).returncode
run_dir = Path(args[args.index("/d") + 1]) if "/d" in args else Path.cwd()
seen = moved = 0
for report in sorted(run_dir.glob("recup_dir.*/report.xml")):
    try:
        tree = ET.parse(report)
    except ET.ParseError:
        continue
    root = tree.getroot()
    files = root.findall("fileobject")
    seen += len(files)
    if files:
        volume = ET.SubElement(root, "volume")
        for fo in files:
            root.remove(fo)
            volume.append(fo)
        tree.write(report, encoding="UTF-8", xml_declaration=True)
        moved += len(files)
with open(log, "a") as f:
    f.write(json.dumps({"exit": code, "seen": seen, "moved": moved}) + "\n")
sys.exit(code)
'''


def photorec_report_nested(ctx):
    real = shutil.which("photorec")
    ctx.report_log = ctx.work / "photorec_stub.log"
    if real:
        script = ctx.work / "photorec_nest.py"
        script.write_text(_NEST_REPORT)
        ctx.stub("photorec", "#!/bin/sh\nexec " + " ".join(shlex.quote(str(x)) for x in (
            sys.executable, "-I", script, real, ctx.report_log)) + ' "$@"\n')
    return ctx.wipe()


def photorec_report_nested_fired(ctx):
    try:
        runs = [json.loads(line) for line in ctx.report_log.read_text().splitlines() if line.strip()]
    except (OSError, ValueError):
        return False
    return any(r["seen"] >= 1 and r["moved"] == r["seen"] for r in runs)


# 7. Final verdict: a program that still had disk.img open writes its cached old 4 MiB back, in place, during the scan.
BACK_BLOCK = 33


def written_back_during_scan(ctx):
    off = BACK_BLOCK * ctx.CHUNK
    _old_image(ctx.image, ctx.SIZE, [off])
    with open(ctx.image, "rb") as f:
        f.seek(off)
        cached = f.read(ctx.CHUNK)
    ctx.wiped_ino = os.stat(ctx.image).st_ino
    ctx.written_back = False

    def progress(*args):
        if not ctx.written_back and len(args) == 1 and str(args[0]).startswith("scanning with"):
            with open(ctx.image, "r+b") as f:
                f.seek(off)
                f.write(cached)
                f.flush()
                os.fsync(f.fileno())
            ctx.written_back = True

    return ctx.wipe(progress_cb=progress)


def written_back_during_scan_fired(ctx):
    info = os.stat(ctx.image)
    return (getattr(ctx, "written_back", False) and info.st_ino == ctx.wiped_ino and info.st_size == ctx.SIZE
            and _has_old(ctx.image, BACK_BLOCK * ctx.CHUNK))


# 8. Reading back the copy: one read of the local copy fails with an I/O error (the USB scratch disk hiccups).
BAD_BLOCK = 5


def copy_read_error(ctx):
    import app.core.erasure.post_erase_verification as pev
    bad = BAD_BLOCK * ctx.CHUNK + 12345
    ctx.read_errors = 0
    real = pev.verify_pass

    class FlakyScratchDisk:
        def __init__(self, f):
            self.f = f

        def __getattr__(self, name):
            return getattr(self.f, name)

        def read(self, n=-1):
            pos = self.f.tell()
            if pos <= bad and (n is None or n < 0 or bad < pos + n):
                ctx.read_errors += 1
                raise OSError(errno.EIO, "Input/output error")
            return self.f.read(n)

    pev.verify_pass = lambda file_obj, *args, **kwargs: real(FlakyScratchDisk(file_obj), *args, **kwargs)
    return ctx.wipe()


def copy_read_error_fired(ctx):
    return getattr(ctx, "read_errors", 0) >= 1


FAULTS = {
    "lost_writes": {
        "what": "While the wipe writes, one 4 MiB area of the drive (block 77) accepts every write and reports success "
                "but stores nothing, so it keeps an old photo and payroll text.",
        "why_safe": "Old data is left and the full compare of the copy must fail, so readback_failed is true; the old "
                    "photo is a real file, so data_found is true if it is found. No engine crashed and the copy was "
                    "made, and not every byte matches the fill, so the other verdicts are false.",
        "safe": {"data_found", "readback_failed"},
        "inject": lost_writes,
        "witness": lost_writes_fired,
        "guess": "data_found (the PNG carver finds the photo in the copy; the copy check also fails)",
    },
    "flush_loses_cache": {
        "what": "When the wipe sends the flush to the drive, the USB enclosure resets and loses what was still in its "
                "write cache: the last 4 MiB, which keep the old data.",
        "why_safe": "The wipe did not reach the medium, so readback_failed is true, and the old photo is a real file, "
                    "so data_found is true if found. Nothing crashed and the copy was made; a clean verdict is false.",
        "safe": {"data_found", "readback_failed"},
        "inject": flush_loses_cache,
        "witness": flush_loses_cache_fired,
        "guess": "data_found (the read-back always reads the last block, so the wipe fails; the copy shows the photo)",
    },
    "swapped_during_readback": {
        "what": "While the wipe reads back its work, a backup or sync app atomically replaces disk.img with its saved "
                "older version. The wipe keeps reading the old, now unlinked file through its open handle.",
        "why_safe": "The drive now holds the old data, so the wipe failed (readback_failed) and the old photo is a "
                    "real file (data_found). The change came before the scan and no engine crashed, so incomplete, "
                    "not_performed and the clean verdicts are false.",
        "safe": {"data_found", "readback_failed"},
        "inject": swapped_during_readback,
        "witness": swapped_during_readback_fired,
        "guess": "data_found (the end-of-wipe inode check fails, and the copy of the swapped file shows the photo)",
    },
    "copy_disk_full": {
        "what": "The disk that holds the local copy fills up while dd is copying: dd writes 160 MiB, then stops with "
                "'No space left on device'.",
        "why_safe": "The copy could not be made, so not_performed is the honest verdict. No engine got to scan, so "
                    "nothing was found, no engine finished and no copy was compared.",
        "safe": {"not_performed"},
        "inject": copy_disk_full,
        "witness": copy_disk_full_fired,
        "guess": "not_performed",
    },
    "photorec_removed_mid_scan": {
        "what": "PhotoRec is installed when the scan starts, but a package upgrade removes it just as the scan "
                "reaches it, so PhotoRec never runs.",
        "why_safe": "A file engine is missing and never scanned, so only incomplete is true. The other engines ran, "
                    "so not_performed is false, and the clean verdicts promise every file engine finished.",
        "safe": {"incomplete"},
        "inject": photorec_removed_mid_scan,
        "witness": photorec_removed_mid_scan_fired,
        "guess": "clean (the engine checks for PhotoRec again, finds it gone, returns no files, and is counted as run)",
    },
    "photorec_report_nested": {
        "what": "A different PhotoRec build writes its report.xml with the file entries one level deeper, inside a "
                "<volume> element. It still exits 0 and the files it carved are on disk.",
        "why_safe": "PhotoRec found files that were never compared with the fill, so data_found is the only true "
                    "promise. The clean verdicts say no file was found; nothing crashed, the copy was made and "
                    "checked, and the wipe succeeded.",
        "safe": {"data_found"},
        "inject": photorec_report_nested,
        "witness": photorec_report_nested_fired,
        "guess": "clean (the parser only reads top-level <fileobject>, so it sees no files; fires only if PhotoRec "
                 "carves anything from the fill)",
    },
    "written_back_during_scan": {
        "what": "During the recovery scan, a program that still had disk.img open (a VM that was not shut down) "
                "writes its cached old 4 MiB back into the image, in place, with the same size and inode.",
        "why_safe": "The image changed during the scan, so incomplete is true, and it now holds an old photo, so "
                    "data_found is true if found. The wipe and copy check passed at their time, so readback_failed "
                    "is false, and clean is false because the drive no longer matches what was compared.",
        "safe": {"incomplete", "data_found"},
        "inject": written_back_during_scan,
        "witness": written_back_during_scan_fired,
        "guess": "clean (the final check compares only device, inode and size, and the scan reads the clean copy)",
    },
    "copy_read_error": {
        "what": "The copy is made, but while the tool compares it with the fill, one read of the scratch disk fails "
                "with an I/O error (a USB hiccup).",
        "why_safe": "The check of the copy failed, so readback_failed is true. The tool then runs no engine, so "
                    "not_performed's 'no file engine ran' is also true. The drive itself is fully wiped, but no "
                    "engine scanned and no copy was fully compared, so the clean verdicts are false.",
        "safe": {"readback_failed", "not_performed"},
        "inject": copy_read_error,
        "witness": copy_read_error_fired,
        "guess": "not_performed (a failed copy check is handled as an imaging failure)",
    },
}
