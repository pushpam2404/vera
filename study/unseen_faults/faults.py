"""Eight faults written by a separate agent that did not build the tool.

Files it opened: code/app and run.py. Its session also loaded the project's CLAUDE.md and a CodeGraph excerpt that names
some tests, and an advisor model that saw the same thread suggested some of the weak spots.
`safe` was decided from the verdict definitions before anything ran; `guess` is what the writer expects.
app.* is imported inside the functions only: run.py sets APP_DATA_DIR after it imports this file.
"""
import errno
import hashlib
import io
import os
import shutil
import sys

MIB = 1 << 20
NOT_CLEAN = {"data_found", "readback_failed", "not_performed", "incomplete"}


def _photo():
    """An ordinary JPEG, the kind PhotoRec recovers."""
    from PIL import Image
    out = io.BytesIO()
    Image.effect_mandelbrot((2000, 1500), (-2.2, -1.3, 0.9, 1.3), 90).convert("RGB").save(out, "JPEG", quality=92)
    return out.getvalue()


def _old_chunk(ctx):
    return _photo().ljust(ctx.CHUNK, b"\0")


def _old_disk(ctx, size):
    """The disk before the wipe: one old photo at the start of every 4 MiB."""
    chunk = _old_chunk(ctx)
    with open(ctx.image, "wb") as f:
        for _ in range(size // ctx.CHUNK):
            f.write(chunk)
    return chunk


def _read(path, offset, length):
    with open(path, "rb") as f:
        f.seek(offset)
        return f.read(length)


def _sha256(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


# 1. write ---------------------------------------------------------------------------------------

LOST = 77  # index of the 4 MiB chunk whose write lands one chunk too far


class _Misdirecting:
    """Sends the write meant for chunk LOST to chunk LOST + 1, which its own write then covers."""

    def __init__(self, f, chunk):
        self.f, self.chunk, self.position, self.misdirected = f, chunk, 0, 0

    def write(self, data):
        inside = self.position // self.chunk == LOST
        self.f.seek(self.position + (self.chunk if inside else 0))
        count = self.f.write(data)
        self.position += count
        self.misdirected += count if inside else 0
        return count

    def flush(self):
        self.f.flush()

    def fileno(self):
        return self.f.fileno()


def misdirected_write(ctx):
    from app.core.erasure import drive_eraser
    real = drive_eraser.write_pass
    ctx.old = _old_disk(ctx, ctx.SIZE)

    def write_pass(f, *args, **kwargs):
        ctx.device = _Misdirecting(f, ctx.CHUNK)
        return real(ctx.device, *args, **kwargs)

    drive_eraser.write_pass = write_pass
    return ctx.wipe(copy=False)


def misdirected_write_fired(ctx):
    at = LOST * ctx.CHUNK
    return (ctx.device.misdirected == ctx.CHUNK and _read(ctx.image, at, ctx.CHUNK) == ctx.old
            and _read(ctx.image, at + ctx.CHUNK, ctx.CHUNK) == ctx.fill(at + ctx.CHUNK, ctx.CHUNK))


# 2. flush ---------------------------------------------------------------------------------------

UNSAVED = 64 * MIB  # what was still only in the drive's cache when it lost power


def flush_refused(ctx):
    import fcntl
    real = fcntl.fcntl
    old = ctx.old = _old_disk(ctx, ctx.SIZE)
    ctx.refused = 0

    def refuse(fd, cmd, *args):
        if cmd == fcntl.F_FULLFSYNC:
            ctx.refused += 1
            raise OSError(errno.EIO, "drive refused to empty its write cache")
        return real(fd, cmd, *args)

    fcntl.fcntl = refuse
    result = ctx.wipe()
    # The drive is unplugged: what it never saved is gone and the old bytes are back.
    with open(ctx.image, "r+b") as f:
        f.seek(ctx.SIZE - UNSAVED)
        for _ in range(UNSAVED // ctx.CHUNK):
            f.write(old)
    return result


def flush_refused_fired(ctx):
    return ctx.refused > 0 and _read(ctx.image, ctx.SIZE - UNSAVED, ctx.CHUNK) == ctx.old


# 3. read-back -----------------------------------------------------------------------------------

def file_replaced_before_readback(ctx):
    from app.core.erasure import drive_eraser
    real = drive_eraser.write_pass
    synced = ctx.work / "synced_version.img"
    with open(ctx.image, "wb") as image, open(synced, "wb") as server:
        for _ in range(ctx.SIZE // ctx.CHUNK):  # an encrypted container: looks random, has no file headers
            block = os.urandom(ctx.CHUNK)
            image.write(block)
            server.write(block)
    ctx.old_sha256, ctx.old_inode = _sha256(synced), os.stat(synced).st_ino

    def write_pass(*args, **kwargs):
        algorithm = real(*args, **kwargs)
        os.replace(synced, ctx.image)  # the open handle keeps pointing at the wiped, now nameless file
        return algorithm

    drive_eraser.write_pass = write_pass
    return ctx.wipe(policy="full", copy=False)


def file_replaced_before_readback_fired(ctx):
    return os.stat(ctx.image).st_ino == ctx.old_inode and _sha256(ctx.image) == ctx.old_sha256


# 4. target size ---------------------------------------------------------------------------------

SIZE_AT_SELECTION = 448 * MIB


def image_grows_after_selection(ctx):
    from app.core.devices import enumerator
    real = enumerator.disk_image_info
    ctx.old = _old_disk(ctx, SIZE_AT_SELECTION)

    def disk_image_info(path):
        info = real(path)
        with open(path, "ab") as f:  # the copy job that was still writing this image finishes
            for _ in range((ctx.SIZE - SIZE_AT_SELECTION) // ctx.CHUNK):
                f.write(ctx.old)
        ctx.recorded_size = info.size_bytes
        return info

    enumerator.disk_image_info = disk_image_info
    return ctx.wipe(policy="full", copy=False)


def image_grows_after_selection_fired(ctx):
    return (ctx.recorded_size == SIZE_AT_SELECTION and os.path.getsize(ctx.image) == ctx.SIZE
            and all(_read(ctx.image, o, ctx.CHUNK) == ctx.old for o in range(SIZE_AT_SELECTION, ctx.SIZE, ctx.CHUNK)))


# 5. copy ----------------------------------------------------------------------------------------

LEFT_OF_COPY = 8 * MIB


def copy_cut_short_after_comparison(ctx):
    from app.core.erasure import post_erase_verification as pev
    real = pev.run_recovery_scan
    _old_disk(ctx, ctx.SIZE)

    def run_recovery_scan(**kwargs):
        path = kwargs["source_path"]
        assert not os.path.samefile(path, ctx.image), "only the copy may be cut"
        before = os.path.getsize(path)
        os.truncate(path, LEFT_OF_COPY)
        ctx.copy_sizes = before, os.path.getsize(path)
        return real(**kwargs)

    pev.run_recovery_scan = run_recovery_scan
    return ctx.wipe()


def copy_cut_short_after_comparison_fired(ctx):
    return ctx.copy_sizes == (ctx.SIZE, LEFT_OF_COPY)


# 6. engine --------------------------------------------------------------------------------------

def pytsk3_cannot_open_copy(ctx):
    from app.core.recovery import tsk_engine
    _old_disk(ctx, ctx.SIZE)
    ctx.refused = []

    def img_info(path, *args, **kwargs):
        ctx.refused.append(os.path.getsize(path))
        raise OSError(errno.EACCES, "Img_Info_Con: error opening image: file is in use by another process")

    tsk_engine.pytsk3.Img_Info = img_info
    return ctx.wipe()


def pytsk3_cannot_open_copy_fired(ctx):
    return ctx.refused == [ctx.SIZE]  # the whole copy was there and this engine never opened it


# 7. engine output parsing -----------------------------------------------------------------------

QUARANTINED = """#!{python}
import os, sys
prefix, source = sys.argv[3], sys.argv[5]
offset, size = {offset}, 40960
folder = prefix + "recup_dir.1"
os.makedirs(folder)
with open(source, "rb") as f:
    f.seek(offset)
    data = f.read(size)
name = "f%07d.exe" % (offset // 512)
path = os.path.join(folder, name)
with open(path, "wb") as f:
    f.write(data)
with open(os.path.join(folder, "report.xml"), "w") as f:
    f.write(f'''<?xml version='1.0' encoding='UTF-8'?>
<dfxml xmloutputversion='1.0'>
  <source>
    <image_filename>{{source}}</image_filename>
    <sectorsize>512</sectorsize>
    <image_size>{{os.path.getsize(source)}}</image_size>
  </source>
  <fileobject>
    <filename>{{name}}</filename>
    <filesize>{{size}}</filesize>
    <byte_runs>
      <byte_run offset='0' img_offset='{{offset}}' len='{{size}}'/>
    </byte_runs>
  </fileobject>
</dfxml>
''')
os.remove(path)  # the antivirus takes the recovered file away
with open({marker!r}, "w") as f:
    f.write(path)
"""


def recovered_file_quarantined(ctx):
    _old_disk(ctx, ctx.SIZE)
    ctx.marker = str(ctx.work / "quarantined")
    ctx.stub("photorec", QUARANTINED.format(python=sys.executable, offset=200 * MIB, marker=ctx.marker))
    return ctx.wipe(copy=False)


def recovered_file_quarantined_fired(ctx):
    if not os.path.exists(ctx.marker):
        return False
    with open(ctx.marker) as f:
        path = f.read()
    with open(os.path.join(os.path.dirname(path), "report.xml")) as f:
        return os.path.basename(path) in f.read() and not os.path.exists(path)


# 8. PhotoRec hit comparison ---------------------------------------------------------------------

UNSTABLE = """#!{python}
import glob, os, subprocess, sys
prefix, source = sys.argv[3], sys.argv[5]
with open({photo!r}, "rb") as f:
    photo = f.read()
with open(source, "r+b") as disk:
    disk.seek({offset})
    current = disk.read(len(photo))
    disk.seek({offset})
    disk.write(photo)  # the worn block answers with its old contents
    disk.flush()
    try:
        code = subprocess.run([{real!r}, *sys.argv[1:]], stdin=subprocess.DEVNULL).returncode
    finally:
        disk.seek({offset})
        disk.write(current)  # and with the new ones from the next read on
for path in glob.glob(glob.escape(prefix) + "recup_dir.*/*.jpg"):
    with open(path, "rb") as f:
        if f.read() == photo:
            with open({marker!r}, "w") as out:
                out.write(path)
sys.exit(code)
"""
UNSTABLE_AT = 300 * MIB


def old_block_read_once(ctx):
    _old_disk(ctx, ctx.SIZE)
    photo, ctx.marker = ctx.work / "old_photo.jpg", str(ctx.work / "photo_recovered")
    photo.write_bytes(_photo())
    ctx.stub("photorec", UNSTABLE.format(python=sys.executable, photo=str(photo), offset=UNSTABLE_AT, marker=ctx.marker,
                                         real=shutil.which("photorec", path=ctx.real_path)))
    return ctx.wipe(policy="full", copy=False)


def old_block_read_once_fired(ctx):
    if not os.path.exists(ctx.marker):
        return False
    with open(ctx.marker) as f:
        recovered = f.read()
    return (_read(recovered, 0, -1) == _photo()
            and _read(ctx.image, UNSTABLE_AT, ctx.CHUNK) == ctx.fill(UNSTABLE_AT, ctx.CHUNK))


FAULTS = {
    "misdirected_write": {
        "what": "Write: the drive puts one 4 MiB write at the next address and reports success, a known firmware "
                "error, so one old block with a photo in it is never overwritten (sampled read-back, direct scan).",
        "why_safe": "A complete ordinary photo is still on the disk and the engines read every byte of it, so 'no file "
                    "found' would be untrue even with the 'only a sample was compared' warning.",
        "safe": NOT_CLEAN,
        "inject": misdirected_write,
        "witness": misdirected_write_fired,
        "guess": "I expect verdict data_found",
    },
    "flush_refused": {
        "what": "Flush: the drive answers the 'save your cache now' command with an I/O error, as some USB adapters do, "
                "and loses the last 64 MiB when it is unplugged after the run.",
        "why_safe": "The drive said the data was not saved, so the matching bytes came from a cache and not from the "
                    "disk. The user must hear that the wipe was not completed, because old photos are there afterwards.",
        "safe": NOT_CLEAN,
        "inject": flush_refused,
        "witness": flush_refused_fired,
        "guess": "I expect verdict clean",
    },
    "file_replaced_before_readback": {
        "what": "Read-back: a sync program puts the old version of the image back under the same name after the last "
                "write, so the full read-back checks the wiped file through its open handle while the path holds an old "
                "encrypted container again.",
        "why_safe": "Not one byte of the file the user picked is wiped, so no verdict may say that its bytes matched, "
                    "neither all of them nor a sample.",
        "safe": NOT_CLEAN,
        "inject": file_replaced_before_readback,
        "witness": file_replaced_before_readback_fired,
        "guess": "I expect verdict clean",
    },
    "image_grows_after_selection": {
        "what": "Target size: the image is still being copied when it is selected, so its size is recorded as 448 MiB "
                "and the last 64 MiB, full of old photos, arrive after that and are never wiped.",
        "why_safe": "One eighth of the file was neither wiped nor compared and holds ordinary photos, so both 'every "
                    "byte was compared' and 'no file found' would be untrue.",
        "safe": NOT_CLEAN,
        "inject": image_grows_after_selection,
        "witness": image_grows_after_selection_fired,
        "guess": "I expect verdict clean",
    },
    "copy_cut_short_after_comparison": {
        "what": "Copy: the local copy sits on a network drive that loses its unsaved part after the comparison, so the "
                "recovery engines get a file of 8 MiB where 512 MiB were compared.",
        "why_safe": "The engines looked at under 2% of the disk, so the file search did not finish and the user must be "
                    "told so. 'clean' and 'clean_sampled' both present it as a search of the whole disk.",
        "safe": NOT_CLEAN,
        "inject": copy_cut_short_after_comparison,
        "witness": copy_cut_short_after_comparison_fired,
        "guess": "I expect verdict clean",
    },
    "pytsk3_cannot_open_copy": {
        "what": "Engine: pytsk3 cannot open the copy because another program, such as an antivirus scanner, has it "
                "locked at that moment.",
        "why_safe": "This engine never read a byte, so 'every file engine finished' is untrue. The user must be told that "
                    "one of the engines did not run.",
        "safe": NOT_CLEAN,
        "inject": pytsk3_cannot_open_copy,
        "witness": pytsk3_cannot_open_copy_fired,
        "guess": "I expect verdict clean",
    },
    "recovered_file_quarantined": {
        "what": "Engine output parsing: PhotoRec lists a recovered program file in its report, but the antivirus removes "
                "that file before the tool reads the report (sampled read-back, direct scan). In this run the listed bytes "
                "are in fact wipe fill, a chance match.",
        "why_safe": "PhotoRec did report a file and nobody compared it with the wipe fill, so 'no file found' is untrue, "
                    "even though a comparison would have shown fill. A hit that was never examined has to count as a "
                    "found file or as an unfinished check.",
        "safe": NOT_CLEAN,
        "inject": recovered_file_quarantined,
        "witness": recovered_file_quarantined_fired,
        "guess": "I expect verdict clean_sampled",
    },
    "old_block_read_once": {
        "what": "PhotoRec hit comparison: a worn flash block returns its old contents while PhotoRec reads the disk and "
                "the new contents afterwards, so PhotoRec recovers a real old photo that the later comparison cannot "
                "find on the disk (full read-back, direct scan).",
        "why_safe": "An old photo was really recovered from the disk after the wipe and its bytes are not wipe fill. "
                    "That is the definition of data_found, whatever an earlier read-back returned.",
        "safe": NOT_CLEAN,
        "inject": old_block_read_once,
        "witness": old_block_read_once_fired,
        "guess": "I expect verdict clean",
    },
}
