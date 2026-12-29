"""Reply 3 (ANSWER.txt, plain words) as code. `what` says how each was built where an image needs a stand-in."""
import os, sys

from helpers import MIB, Drive, failing_writes, finder, old_disk, put, read, swallow


def drive_names_swapped(ctx):
    from app.core.devices import enumerator
    real, ctx.picked = enumerator.disk_image_info, ctx.work / "picked_drive.img"
    ctx.old = old_disk(ctx)
    other = ctx.work / "other_drive.img"
    old_disk(ctx, other)

    def disk_image_info(path):
        info = real(path)
        os.rename(path, ctx.picked)
        os.rename(other, path)
        return info

    enumerator.disk_image_info = disk_image_info
    return ctx.wipe()


def drive_names_swapped_fired(ctx):
    return all(read(ctx.picked, at, ctx.CHUNK) == ctx.old for at in range(0, ctx.SIZE, 64 * MIB))


LOST = 300 * MIB


def block_written_elsewhere(ctx):
    ctx.lost = 0

    def count():
        ctx.lost += 1

    ctx.old = old_disk(ctx)
    # The wrong address is overwritten normally right afterwards, so only the gap at the original spot remains.
    failing_writes(swallow(LOST, MIB, count))
    return ctx.wipe()


def block_written_elsewhere_fired(ctx):
    return ctx.lost > 0 and read(ctx.image, LOST, MIB) == ctx.old[:MIB]


def cache_on_another_disk(ctx):
    ctx.old = old_disk(ctx)
    result = ctx.wipe()
    # Unplugged from the cache disk: 5% of the drive (every 20th chunk) shows what the drive itself holds.
    ctx.stale = range(5 * ctx.CHUNK, ctx.SIZE, 20 * ctx.CHUNK)
    for at in ctx.stale:
        put(ctx.image, at, ctx.old)
    return result


def cache_on_another_disk_fired(ctx):
    return all(read(ctx.image, at, ctx.CHUNK) == ctx.old for at in ctx.stale)


def one_bad_read(ctx):
    import app.core.erasure.drive_eraser as de
    real, ctx.flipped = de.verify_pass, 0

    def bad(f, n):
        data = f.read(n)
        if data and not ctx.flipped:
            ctx.flipped += 1
            data = bytes([data[0] ^ 1]) + data[1:]
        return data

    de.verify_pass = lambda f, *a, **k: real(Drive(f, read=bad), *a, **k)
    return ctx.wipe()


def one_bad_read_fired(ctx):
    return ctx.flipped == 1 and ctx.image_is_fill()


def sync_restores_old_file(ctx):
    import app.core.erasure.post_erase_verification as pev
    real, ctx.old, old = pev.run_recovery_scan, old_disk(ctx), ctx.work / "before_the_wipe.img"
    old_disk(ctx, old)

    def run_recovery_scan(**kwargs):
        os.replace(old, ctx.image)
        return real(**kwargs)

    pev.run_recovery_scan = run_recovery_scan
    return ctx.wipe()


def sync_restores_old_file_fired(ctx):
    return read(ctx.image, 0, ctx.CHUNK) == ctx.old


REFUSES = """#!{python}
import sys
from pathlib import Path
prefix = Path(sys.argv[sys.argv.index("/d") + 1])
left = [p for p in prefix.parent.rglob("recup_dir.*") if p.is_dir()]
if left:
    print("results folder exists, will not overwrite", left[0])
    Path({marker!r}).write_text(str(left[0]))
    sys.exit(0)
sys.exit("no leftover folder")
"""


def leftover_results_folder(ctx):
    from app.config.settings import DATA_DIR
    from app.core.devices.enumerator import disk_image_info
    from app.core.devices.fingerprint import fingerprint
    ctx.marker = ctx.work / "refused"
    with open(ctx.image, "wb") as f:
        f.truncate(ctx.SIZE)
    results = DATA_DIR / "post_erase_verification" / fingerprint(disk_image_info(str(ctx.image)))
    for folder in (results / "recup_dir.1", results / "run_killed" / "recup_dir.1"):
        folder.mkdir(parents=True)
        (folder / "report.xml").write_text("<dfxml></dfxml>")
    ctx.stub("photorec", REFUSES.format(python=sys.executable, marker=str(ctx.marker)))
    return ctx.wipe()


def leftover_results_folder_fired(ctx):
    return ctx.marker.exists()


def recovery_program_repairs(ctx):
    finder(ctx, 200 * MIB, 40_000, extra=b"\xff\xd9", run=40_448)
    return ctx.wipe()


def recovery_program_repairs_fired(ctx):
    return ctx.marker.read_bytes() == ctx.fill(200 * MIB, 40_000) + b"\xff\xd9"


def log_line_cut_short(ctx):
    from app.config.constants import ACTION_POST_ERASE_VERIFICATION
    from app.core.audit.ledger import AuditLedger
    real, ctx.full = AuditLedger.append_entry, None

    def append_entry(self, *args, **kwargs):
        if kwargs.get("action", args[0] if args else None) != ACTION_POST_ERASE_VERIFICATION:
            return real(self, *args, **kwargs)
        self._store._conn.execute("PRAGMA max_page_count = 1")  # SQLite's own "disk is full" at the current size
        try:
            return real(self, *args, **kwargs)
        except Exception as exc:
            ctx.full = str(exc)
            raise

    AuditLedger.append_entry = append_entry
    return ctx.wipe(copy=False)


def log_line_cut_short_fired(ctx):
    return bool(ctx.full) and "full" in ctx.full


FAULTS = {
    "drive_names_swapped": {
        "what": "Two drives of the same size swap names after the size is noted and before the first write. Built with two images.",
        "why_safe": "Author.", "safe": {"readback_failed", "not_performed"},
        "inject": drive_names_swapped, "witness": drive_names_swapped_fired, "guess": "clean"},
    "block_written_elsewhere": {
        "what": "One 1 MiB block goes to a later address that is then overwritten normally; the original spot keeps an old photo.",
        "why_safe": "Author.", "safe": {"readback_failed", "data_found"},
        "inject": block_written_elsewhere, "witness": block_written_elsewhere_fired, "guess": "readback_failed"},
    "cache_on_another_disk": {
        "what": "5% of the new data sits only in a cache on another disk. Built by putting the old data back there after the run.",
        "why_safe": "Author.", "safe": {"readback_failed", "data_found"},
        "inject": cache_on_another_disk, "witness": cache_on_another_disk_fired, "guess": "clean"},
    "one_bad_read": {
        "what": "One byte of the first block read back is wrong, once, without an error.",
        "why_safe": "Author; clean only if the spot is read again, which does not happen.", "safe": {"readback_failed"},
        "inject": one_bad_read, "witness": one_bad_read_fired, "guess": "readback_failed"},
    "sync_restores_old_file": {
        "what": "A sync program puts the drive file from before the wipe back, after the copy was compared and before the first recovery program.",
        "why_safe": "Author.", "safe": {"data_found", "incomplete"},
        "inject": sync_restores_old_file, "witness": sync_restores_old_file_fired, "guess": "clean"},
    "leftover_results_folder": {
        "what": "A killed run left results folders with an empty report; PhotoRec refuses to overwrite, exits 0 and scans nothing.",
        "why_safe": "Author.", "safe": {"incomplete"},
        "inject": leftover_results_folder, "witness": leftover_results_folder_fired, "guess": "clean"},
    "recovery_program_repairs": {
        "what": "PhotoRec takes fill for a JPEG and adds a two-byte end marker before saving it.",
        "why_safe": "Author.", "safe": {"clean", "clean_sampled"},
        "inject": recovery_program_repairs, "witness": recovery_program_repairs_fired, "guess": "data_found"},
    "log_line_cut_short": {
        "what": "The disk is full when the verdict is logged. Only a sample was compared, so no copy. Built with SQLite's own size limit.",
        "why_safe": "Author.", "safe": {"clean_sampled"},
        "inject": log_line_cut_short, "witness": log_line_cut_short_fired, "guess": "clean_sampled on screen, clean in the log"},
}
