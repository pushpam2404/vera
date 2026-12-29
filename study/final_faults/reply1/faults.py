"""Reply 1 (ANSWER.txt, plain words) as code. `what` says how each was built where an image needs a stand-in."""
import errno, os, shlex, shutil, stat
from pathlib import Path

from helpers import MIB, failing_writes, finder, old_disk, put, read, swallow, without_photorec

UNSAVED = 64 * MIB


def hidden_sectors(ctx):
    ctx.hidden = ctx.work / "hidden_area.bin"  # what the firmware hides: no address of the drive reaches it
    ctx.old = old_disk(ctx)
    ctx.hidden.write_bytes(ctx.old)
    return ctx.wipe()


def hidden_sectors_fired(ctx):
    return ctx.hidden.read_bytes() == ctx.old


def storage_full_during_wipe(ctx):
    ctx.old, ctx.short, full = old_disk(ctx), 0, 256 * MIB + MIB

    def write(f, data):
        room = full - f.tell()
        if room >= len(data):
            return f.write(data)
        if room <= 0:
            raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))
        ctx.short += 1
        return f.write(memoryview(data)[:room])

    failing_writes(write)
    return ctx.wipe()


def storage_full_during_wipe_fired(ctx):
    return ctx.short > 0 and read(ctx.image, ctx.SIZE - ctx.CHUNK, ctx.CHUNK) == ctx.old


def flush_error(ctx):
    import fcntl
    real, ctx.old, ctx.refused = fcntl.fcntl, old_disk(ctx), 0

    def refuse(fd, cmd, *args):
        if cmd == fcntl.F_FULLFSYNC:
            ctx.refused += 1
            raise OSError(errno.EIO, os.strerror(errno.EIO))
        return real(fd, cmd, *args)

    fcntl.fcntl = refuse
    result = ctx.wipe()
    for at in range(ctx.SIZE - UNSAVED, ctx.SIZE, ctx.CHUNK):  # the later power loss
        put(ctx.image, at, ctx.old)
    return result


def flush_error_fired(ctx):
    return ctx.refused > 0 and read(ctx.image, ctx.SIZE - UNSAVED, ctx.CHUNK) == ctx.old


SECTOR = 300 * MIB + 8192


def sector_missed_by_sample(ctx):
    ctx.dropped = 0

    def count():
        ctx.dropped += 1

    failing_writes(swallow(SECTOR, 4096, count))
    for _ in range(30):  # repeat until the sample misses the sector, as the answer says
        ctx.old = old_disk(ctx)
        result = ctx.wipe()
        if result.erase.ok:
            break
    ctx.sample_passed = result.erase.ok
    return result


def sector_missed_by_sample_fired(ctx):
    at = SECTOR % ctx.CHUNK
    return ctx.dropped > 0 and ctx.sample_passed and read(ctx.image, SECTOR, 4096) == ctx.old[at : at + 4096]


def computer_full_during_copy(ctx):
    ctx.log = ctx.work / "dd.log"
    ctx.stub("dd", f"""#!/bin/sh
for a in "$@"; do case "$a" in of=*) out="${{a#of=}}";; esac; done
{shlex.quote(shutil.which("dd"))} "$@" count=40 2>/dev/null
stat -f %z "$out" > {shlex.quote(str(ctx.log))}
echo "dd: $out: No space left on device" >&2
exit 1
""")
    return ctx.wipe()


def computer_full_during_copy_fired(ctx):
    return 0 < int(ctx.log.read_text()) < ctx.SIZE


def recovery_program_missing(ctx):
    ctx.gone = without_photorec(ctx)
    return ctx.wipe()


def recovery_program_missing_fired(ctx):
    return ctx.gone


def fill_taken_for_a_file(ctx):
    finder(ctx, 200 * MIB, 40_000)
    return ctx.wipe()


def fill_taken_for_a_file_fired(ctx):
    return ctx.marker.read_bytes() == ctx.fill(200 * MIB, 40_000)


def copy_cannot_be_deleted(ctx):
    import app.core.erasure.post_erase_verification as pev
    real = pev.run_recovery_scan

    def run_recovery_scan(**kwargs):
        summary = real(**kwargs)
        ctx.copy = Path(kwargs["source_path"])
        os.chflags(ctx.copy, stat.UF_IMMUTABLE)
        return summary

    pev.run_recovery_scan = run_recovery_scan
    return ctx.wipe()


def copy_cannot_be_deleted_fired(ctx):
    left = ctx.copy.exists() and ctx.copy != ctx.image
    os.chflags(ctx.copy, 0)
    return left


FAULTS = {
    "hidden_sectors": {
        "what": "Firmware hides sectors, so the reported size is too small. Built as a separate file with old data that the image's addresses do not reach.",
        "why_safe": "Author: incomplete if detected, otherwise no verdict is honest.", "safe": {"incomplete"},
        "inject": hidden_sectors, "witness": hidden_sectors_fired, "guess": "clean"},
    "storage_full_during_wipe": {
        "what": "The disk under the image fills up at 257 MiB: one write returns a short count, later ones fail with 'no space'.",
        "why_safe": "Author.", "safe": {"readback_failed"},
        "inject": storage_full_during_wipe, "witness": storage_full_during_wipe_fired, "guess": "readback_failed"},
    "flush_error": {
        "what": "The flush returns an I/O error; reads still see the new data; after the run a power loss brings back the last 64 MiB.",
        "why_safe": "Author.", "safe": {"readback_failed"},
        "inject": flush_error, "witness": flush_error_fired, "guess": "clean"},
    "sector_missed_by_sample": {
        "what": "One 4 KiB sector silently refuses the overwrite and the sample misses it.",
        "why_safe": "Author.", "safe": {"readback_failed"},
        "inject": sector_missed_by_sample, "witness": sector_missed_by_sample_fired, "guess": "readback_failed"},
    "computer_full_during_copy": {
        "what": "The computer's disk fills up while dd copies: a partial copy and a failure exit.",
        "why_safe": "Author.", "safe": {"not_performed"},
        "inject": computer_full_during_copy, "witness": computer_full_during_copy_fired, "guess": "not_performed"},
    "recovery_program_missing": {
        "what": "PhotoRec is not installed.",
        "why_safe": "Author.", "safe": {"incomplete"},
        "inject": recovery_program_missing, "witness": recovery_program_missing_fired, "guess": "incomplete"},
    "fill_taken_for_a_file": {
        "what": "PhotoRec carves a file out of pure fill, and the filter cannot recognise it. Built by a report that gives no position for the file.",
        "why_safe": "Author: clean or clean_sampled, depending on whether every byte was compared.", "safe": {"clean", "clean_sampled"},
        "inject": fill_taken_for_a_file, "witness": fill_taken_for_a_file_fired, "guess": "data_found"},
    "copy_cannot_be_deleted": {
        "what": "The system refuses to delete the local copy at the end. Built with macOS's immutable flag, set after the scan.",
        "why_safe": "Author.", "safe": {"clean"},
        "inject": copy_cannot_be_deleted, "witness": copy_cannot_be_deleted_fired, "guess": "clean"},
}
