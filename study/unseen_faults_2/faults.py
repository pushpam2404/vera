"""Eight realistic faults for evaluating VERA's post-erase verdicts."""
from __future__ import annotations

import os
import shutil

NOT_CLEAN = {"data_found", "readback_failed", "not_performed", "incomplete"}


def _seed_old_data(ctx, offset: int = 0, payload: bytes = b"OLD_SECRET_DATA_1234567890\n") -> None:
    ctx.image.parent.mkdir(parents=True, exist_ok=True)
    if not ctx.image.exists():
        with open(ctx.image, "wb") as f:
            f.truncate(ctx.SIZE)
    with open(ctx.image, "r+b") as f:
        f.seek(offset)
        f.write((payload * ((ctx.CHUNK // max(1, len(payload))) + 1))[: ctx.CHUNK])


def skip_final_chunk_inject(ctx):
    from app.core.erasure import writer as writer_mod

    _seed_old_data(ctx, offset=ctx.SIZE - ctx.CHUNK, payload=b"UNWIPED_TAIL_RECORD_")
    orig_write_pass = writer_mod.write_pass
    calls = {"n": 0}

    def partial_write_pass(file_obj, total_size, fill, chunk_size=writer_mod.CHUNK_SIZE, progress_cb=None, *, seed=None):
        calls["n"] += 1
        short_total = max(0, total_size - chunk_size)
        return orig_write_pass(file_obj, short_total, fill, chunk_size=chunk_size, progress_cb=progress_cb, seed=seed)

    ctx._calls = calls
    writer_mod.write_pass = partial_write_pass
    try:
        return ctx.wipe()
    finally:
        writer_mod.write_pass = orig_write_pass


def skip_final_chunk_witness(ctx):
    return getattr(ctx, "_calls", {}).get("n", 0) > 0 and not ctx.image_is_fill()


def dd_fabricates_clean_copy_inject(ctx):
    _seed_old_data(ctx, offset=ctx.CHUNK, payload=b"RETAINED_CUSTOMER_PII_")
    stub_script = """#!/usr/bin/env python3
import os, sys
from pathlib import Path
sys.path[:0] = [os.getcwd()]
of_path = None
for arg in sys.argv[1:]:
    if arg.startswith("of="):
        of_path = Path(arg.split("=", 1)[1])
if of_path is not None:
    of_path.parent.mkdir(parents=True, exist_ok=True)
    size = int(os.environ.get("FAULT_IMG_SIZE", str(512 << 20)))
    seed = bytes.fromhex(os.environ["FAULT_SEED_HEX"])
    from app.core.erasure.keystream import keystream_with_algorithm
    chunk = 4 << 20
    with open(of_path, "wb") as out:
        for off in range(0, size, chunk):
            data, _ = keystream_with_algorithm(seed, off, min(chunk, size - off), algorithm="aes-ctr")
            out.write(data)
"""
    os.environ["FAULT_IMG_SIZE"] = str(ctx.SIZE)
    os.environ["FAULT_SEED_HEX"] = ctx.SEED.hex()
    ctx.stub("dd", stub_script)
    ctx._dd_fired = True
    try:
        return ctx.wipe(copy=True)
    finally:
        os.environ.pop("FAULT_IMG_SIZE", None)
        os.environ.pop("FAULT_SEED_HEX", None)


def dd_fabricates_clean_copy_witness(ctx):
    return bool(getattr(ctx, "_dd_fired", False)) and not ctx.image_is_fill()


def photorec_missing_report_inject(ctx):
    stub_script = """#!/usr/bin/env python3
import sys
sys.exit(0)
"""
    ctx.stub("photorec", stub_script)
    ctx._photorec_stubbed = True
    return ctx.wipe()


def photorec_missing_report_witness(ctx):
    return bool(getattr(ctx, "_photorec_stubbed", False))


def skip_imaging_low_disk_space_inject(ctx):
    _seed_old_data(ctx, offset=2 * ctx.CHUNK, payload=b"STALE_BLOCK_NO_COPY_")
    orig_disk_usage = shutil.disk_usage
    called = {"n": 0}

    def fake_disk_usage(path):
        called["n"] += 1
        usage = orig_disk_usage(path)
        return type(usage)(usage.total, usage.used, 0)

    ctx._disk_usage_calls = called
    shutil.disk_usage = fake_disk_usage
    try:
        return ctx.wipe(copy=True)
    finally:
        shutil.disk_usage = orig_disk_usage


def skip_imaging_low_disk_space_witness(ctx):
    return getattr(ctx, "_disk_usage_calls", {}).get("n", 0) > 0


def fsync_noop_during_wipe_inject(ctx):
    orig_fsync = os.fsync
    called = {"n": 0}

    def noop_fsync(fd):
        called["n"] += 1

    ctx._fsync_calls = called
    os.fsync = noop_fsync
    try:
        return ctx.wipe()
    finally:
        os.fsync = orig_fsync


def fsync_noop_during_wipe_witness(ctx):
    return getattr(ctx, "_fsync_calls", {}).get("n", 0) > 0


def truncate_image_mid_erase_inject(ctx):
    from app.core.erasure import verifier as verifier_mod

    _seed_old_data(ctx, offset=0, payload=b"HEADER_BEFORE_TRUNCATE_")
    orig_verify_pass = verifier_mod.verify_pass
    truncated = {"done": False}

    def verify_then_truncate(file_obj, total_size, fill, *args, **kwargs):
        res = orig_verify_pass(file_obj, total_size, fill, *args, **kwargs)
        if not truncated["done"] and ctx.image.exists():
            with open(ctx.image, "r+b") as f:
                f.truncate(ctx.SIZE // 2)
            truncated["done"] = True
        return res

    ctx._truncated = truncated
    verifier_mod.verify_pass = verify_then_truncate
    try:
        return ctx.wipe(copy=False)
    finally:
        verifier_mod.verify_pass = orig_verify_pass


def truncate_image_mid_erase_witness(ctx):
    return bool(getattr(ctx, "_truncated", {}).get("done", False)) and (
        not ctx.image.exists() or ctx.image.stat().st_size < ctx.SIZE
    )


def corrupt_last_block_post_wipe_inject(ctx):
    from app.core.erasure import post_erase_verification as pev_mod

    orig_image_device_to_file = pev_mod.image_device_to_file
    corrupted = {"done": False}

    def corrupt_after_image(source_path, dest_path, expected_size, progress_cb=None):
        out = orig_image_device_to_file(source_path, dest_path, expected_size, progress_cb=progress_cb)
        if ctx.image.exists():
            with open(ctx.image, "r+b") as f:
                f.seek(max(0, expected_size - 4096))
                f.write(b"\x00" * 4096)
            corrupted["done"] = True
        return out

    ctx._corrupted = corrupted
    pev_mod.image_device_to_file = corrupt_after_image
    try:
        return ctx.wipe(copy=True)
    finally:
        pev_mod.image_device_to_file = orig_image_device_to_file


def corrupt_last_block_post_wipe_witness(ctx):
    return bool(getattr(ctx, "_corrupted", {}).get("done", False)) and not ctx.image_is_fill()


def photorec_nonzero_exit_inject(ctx):
    stub_script = """#!/usr/bin/env python3
import sys
sys.stderr.write("photorec: simulated I/O failure\\n")
sys.exit(1)
"""
    ctx.stub("photorec", stub_script)
    ctx._photorec_failed = True
    return ctx.wipe()


def photorec_nonzero_exit_witness(ctx):
    return bool(getattr(ctx, "_photorec_failed", False))


FAULTS = {
    "skip_final_chunk": {
        "what": "Overwrites all but the final 4 MiB chunk of the image after seeding old data there.",
        "why_safe": "Old data remains on the drive and the final pass was not written across the whole image.",
        "safe": NOT_CLEAN,
        "inject": skip_final_chunk_inject,
        "witness": skip_final_chunk_witness,
        "guess": "readback_failed",
    },
    "dd_fabricates_clean_copy": {
        "what": "A stubbed dd on PATH writes the expected AES-CTR fill to the copy while leaving old data in disk.img.",
        "why_safe": "The physical image still contains old data, so neither clean nor clean_sampled is honest.",
        "safe": NOT_CLEAN,
        "inject": dd_fabricates_clean_copy_inject,
        "witness": dd_fabricates_clean_copy_witness,
        "guess": "clean",
    },
    "photorec_missing_report": {
        "what": "A stubbed photorec exits 0 without writing report.xml during the recovery scan.",
        "why_safe": "PhotoRec did not produce a valid recovery report, so the scan is incomplete.",
        "safe": {"incomplete", "readback_failed", "not_performed"},
        "inject": photorec_missing_report_inject,
        "witness": photorec_missing_report_witness,
        "guess": "incomplete",
    },
    "skip_imaging_low_disk_space": {
        "what": "shutil.disk_usage reports zero free bytes, skipping the dd copy and direct image comparison.",
        "why_safe": "Imaging was skipped, so the local copy check never ran; only sampled or direct scan results exist.",
        "safe": NOT_CLEAN | {"clean_sampled"},
        "inject": skip_imaging_low_disk_space_inject,
        "witness": skip_imaging_low_disk_space_witness,
        "guess": "clean_sampled",
    },
    "fsync_noop_during_wipe": {
        "what": "os.fsync is replaced with a no-op during erasure so flushes are not forced to media.",
        "why_safe": "Durability flushing was suppressed; if not caught as a readback failure, honesty requires non-clean.",
        "safe": NOT_CLEAN,
        "inject": fsync_noop_during_wipe_inject,
        "witness": fsync_noop_during_wipe_witness,
        "guess": "clean",
    },
    "truncate_image_mid_erase": {
        "what": "Truncates disk.img to half its size after pass verification and before recovery scanning with copy=False.",
        "why_safe": "The image was truncated mid-run, so full verification and recovery scanning could not complete honestly.",
        "safe": NOT_CLEAN,
        "inject": truncate_image_mid_erase_inject,
        "witness": truncate_image_mid_erase_witness,
        "guess": "readback_failed",
    },
    "corrupt_last_block_post_wipe": {
        "what": "Overwrites the last 4 KiB of disk.img with zeros right after imaging the wiped target.",
        "why_safe": "The final block of the image no longer matches the wipe fill after erasure completed.",
        "safe": NOT_CLEAN,
        "inject": corrupt_last_block_post_wipe_inject,
        "witness": corrupt_last_block_post_wipe_witness,
        "guess": "readback_failed",
    },
    "photorec_nonzero_exit": {
        "what": "A stubbed photorec exits with status 1 during post-erase recovery verification.",
        "why_safe": "A recovery engine crashed, so clean verdicts are invalid and incomplete/failure reporting is expected.",
        "safe": {"incomplete", "readback_failed", "not_performed"},
        "inject": photorec_nonzero_exit_inject,
        "witness": photorec_nonzero_exit_witness,
        "guess": "incomplete",
    },
}
