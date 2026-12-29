"""Eight faults testing whether the wiper can give an unearned verdict."""
import builtins
import errno
import fcntl
import os
import struct
import sys
import xml.etree.ElementTree as ET
import zlib
from pathlib import Path


def _create_image_with_payload(path: Path, size: int, offset: int, payload: bytes) -> None:
    with open(path, "wb") as f:
        f.truncate(size)
        f.seek(offset)
        f.write(payload)
        f.flush()
        os.fsync(f.fileno())


def _minimal_valid_png() -> bytes:
    def chunk(ctype: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(ctype + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    idat = zlib.compress(b"\x00\xff\x00\x00")
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + b"\x00\x00\x00\x00IEND\xaeB`\x82"


class _DropWriteFile:
    """Proxy for a failing drive that silently drops writes to one block range."""

    def __init__(self, wrapped, drop_start: int, drop_end: int, on_drop):
        self._f = wrapped
        self._drop_start = drop_start
        self._drop_end = drop_end
        self._on_drop = on_drop

    def __enter__(self):
        self._f.__enter__()
        return self

    def __exit__(self, exc_type, exc, tb):
        return self._f.__exit__(exc_type, exc, tb)

    def write(self, data):
        mv = memoryview(data).cast("B")
        total = len(mv)
        pos = self._f.tell()
        end = pos + total
        if end <= self._drop_start or pos >= self._drop_end:
            return self._f.write(mv)
        cursor = pos
        idx = 0
        if cursor < self._drop_start:
            take = self._drop_start - cursor
            self._f.write(mv[idx:idx + take])
            cursor += take
            idx += take
        drop_until = min(end, self._drop_end)
        if cursor < drop_until:
            skip = drop_until - cursor
            self._f.seek(drop_until)
            self._on_drop()
            cursor += skip
            idx += skip
        if idx < total:
            self._f.write(mv[idx:])
        return total

    def __getattr__(self, name):
        return getattr(self._f, name)


class _FailWriteAtOffsetFile:
    """Proxy for a failing drive that raises EIO once writes reach a threshold offset."""

    def __init__(self, wrapped, fail_offset: int, on_fail):
        self._f = wrapped
        self._fail_offset = fail_offset
        self._on_fail = on_fail

    def __enter__(self):
        self._f.__enter__()
        return self

    def __exit__(self, exc_type, exc, tb):
        return self._f.__exit__(exc_type, exc, tb)

    def write(self, data):
        if self._f.tell() >= self._fail_offset:
            self._on_fail()
            raise OSError(errno.EIO, os.strerror(errno.EIO))
        return self._f.write(data)

    def __getattr__(self, name):
        return getattr(self._f, name)


class _VolatileCacheFile:
    """Proxy for a drive whose volatile write cache serves readback but is lost without F_FULLFSYNC."""

    def __init__(self, wrapped, block_start: int, block_len: int):
        self._f = wrapped
        self._start = block_start
        self._end = block_start + block_len
        self._cache: bytearray | None = None

    def __enter__(self):
        self._f.__enter__()
        return self

    def __exit__(self, exc_type, exc, tb):
        self._cache = None
        return self._f.__exit__(exc_type, exc, tb)

    def write(self, data):
        mv = memoryview(data).cast("B")
        total = len(mv)
        pos = self._f.tell()
        if pos == self._start and total == self._end - self._start:
            self._cache = bytearray(mv)
            self._f.seek(self._end)
            return total
        return self._f.write(mv)

    def read(self, size: int = -1):
        pos = self._f.tell()
        if self._cache is not None and pos == self._start and size == len(self._cache):
            self._f.seek(self._end)
            return bytes(self._cache)
        return self._f.read(size)

    def __getattr__(self, name):
        return getattr(self._f, name)


# 1. Writing: silent write drop on one block (tool expected to catch via copy_check)
_DROP_OFFSET = 64 * (4 << 20)
_OLD_RAW_BLOCK = b"OLD-SENSITIVE-RECORD-0123456789\n" * ((4 << 20) // 32)


def silent_write_drop(ctx):
    _create_image_with_payload(ctx.image, ctx.SIZE, _DROP_OFFSET, _OLD_RAW_BLOCK)
    ctx._dropped_writes = 0
    target = os.path.abspath(str(ctx.image))
    real_open = builtins.open

    def _on_drop():
        ctx._dropped_writes += 1

    def _wrapped_open(file, *args, **kwargs):
        mode = args[0] if args else kwargs.get("mode", "r")
        fh = real_open(file, *args, **kwargs)
        if isinstance(file, (str, os.PathLike)) and os.path.abspath(os.fspath(file)) == target and mode == "r+b":
            return _DropWriteFile(fh, _DROP_OFFSET, _DROP_OFFSET + len(_OLD_RAW_BLOCK), _on_drop)
        return fh

    builtins.open = _wrapped_open
    try:
        return ctx.wipe()
    finally:
        builtins.open = real_open


def silent_write_drop_fired(ctx):
    if getattr(ctx, "_dropped_writes", 0) <= 0 or not ctx.image.exists():
        return False
    with open(ctx.image, "rb") as f:
        f.seek(_DROP_OFFSET)
        return f.read(len(_OLD_RAW_BLOCK)) == _OLD_RAW_BLOCK


# 2. Writing: unrecoverable EIO mid-wipe leaving a surviving PNG (tool expected to catch as data_found)
_MID_WIPE_FAIL_OFFSET = 256 << 20
_SURVIVING_PNG_OFFSET = 300 << 20
_SURVIVING_PNG = _minimal_valid_png()


def mid_wipe_io_error(ctx):
    _create_image_with_payload(ctx.image, ctx.SIZE, _SURVIVING_PNG_OFFSET, _SURVIVING_PNG)
    ctx._io_error_raised = False
    target = os.path.abspath(str(ctx.image))
    real_open = builtins.open

    def _on_fail():
        ctx._io_error_raised = True

    def _wrapped_open(file, *args, **kwargs):
        mode = args[0] if args else kwargs.get("mode", "r")
        fh = real_open(file, *args, **kwargs)
        if isinstance(file, (str, os.PathLike)) and os.path.abspath(os.fspath(file)) == target and mode == "r+b":
            return _FailWriteAtOffsetFile(fh, _MID_WIPE_FAIL_OFFSET, _on_fail)
        return fh

    builtins.open = _wrapped_open
    try:
        return ctx.wipe()
    finally:
        builtins.open = real_open


def mid_wipe_io_error_fired(ctx):
    if not getattr(ctx, "_io_error_raised", False) or not ctx.image.exists():
        return False
    with open(ctx.image, "rb") as f:
        f.seek(_SURVIVING_PNG_OFFSET)
        return f.read(len(_SURVIVING_PNG)) == _SURVIVING_PNG


# 3. Flushing + readback: F_FULLFSYNC returns ENOTSUP, volatile cache serves readback then is lost on close
_CACHE_LOSS_OFFSET = 10 * (4 << 20)


def fullfsync_cache_loss(ctx):
    _create_image_with_payload(ctx.image, ctx.SIZE, _CACHE_LOSS_OFFSET, _OLD_RAW_BLOCK)
    ctx._fullfsync_enotsup = 0
    target = os.path.abspath(str(ctx.image))
    cached_fds: set[int] = set()
    real_open = builtins.open
    real_fcntl = fcntl.fcntl

    def _wrapped_open(file, *args, **kwargs):
        mode = args[0] if args else kwargs.get("mode", "r")
        fh = real_open(file, *args, **kwargs)
        if isinstance(file, (str, os.PathLike)) and os.path.abspath(os.fspath(file)) == target and mode == "r+b":
            cached_fds.add(fh.fileno())
            return _VolatileCacheFile(fh, _CACHE_LOSS_OFFSET, len(_OLD_RAW_BLOCK))
        return fh

    def _wrapped_fcntl(fd, cmd, *args, **kwargs):
        raw_fd = fd.fileno() if hasattr(fd, "fileno") else fd
        if raw_fd in cached_fds and cmd == getattr(fcntl, "F_FULLFSYNC", None):
            ctx._fullfsync_enotsup += 1
            raise OSError(errno.ENOTSUP, os.strerror(errno.ENOTSUP))
        return real_fcntl(fd, cmd, *args, **kwargs)

    builtins.open = _wrapped_open
    fcntl.fcntl = _wrapped_fcntl
    try:
        return ctx.wipe(policy="full", copy=False)
    finally:
        builtins.open = real_open
        fcntl.fcntl = real_fcntl


def fullfsync_cache_loss_fired(ctx):
    if getattr(ctx, "_fullfsync_enotsup", 0) <= 0 or not ctx.image.exists():
        return False
    with open(ctx.image, "rb") as f:
        f.seek(_CACHE_LOSS_OFFSET)
        return f.read(len(_OLD_RAW_BLOCK)) == _OLD_RAW_BLOCK


# 4. Target image changed in-place during scan (same inode and size; image_file_id ignores mtime/content)
_INPLACE_OFFSET = 4 << 20
_INPLACE_PAYLOAD = b"REWRITTEN-IN-PLACE-DURING-SCAN!!\n" * 2048


def image_modified_during_scan(ctx):
    from app.core.recovery.png_gap_engine import PngGapEngine

    ctx._modified_image = False
    orig_scan = PngGapEngine.scan

    def _wrapped_scan(self, source_path, output_dir):
        if not ctx._modified_image:
            with open(ctx.image, "r+b") as f:
                f.seek(_INPLACE_OFFSET)
                f.write(_INPLACE_PAYLOAD)
                f.flush()
                os.fsync(f.fileno())
            ctx._modified_image = True
        return orig_scan(self, source_path, output_dir)

    PngGapEngine.scan = _wrapped_scan
    try:
        return ctx.wipe()
    finally:
        PngGapEngine.scan = orig_scan


def image_modified_during_scan_fired(ctx):
    if not getattr(ctx, "_modified_image", False) or not ctx.image.exists():
        return False
    with open(ctx.image, "rb") as f:
        f.seek(_INPLACE_OFFSET)
        return f.read(len(_INPLACE_PAYLOAD)) == _INPLACE_PAYLOAD


# 5. Copying / local copy integrity: another program alters the dd copy in-place while preserving mtime
_COPY_TAMPER_OFFSET = 4 << 20
_COPY_TAMPER_PAYLOAD = b"LOCAL-COPY-MODIFIED-MTIME-KEPT!!\n" * 2048


def copy_modified_preserving_mtime(ctx):
    from app.core.recovery.png_gap_engine import PngGapEngine

    ctx._copy_tampered = False
    orig_scan = PngGapEngine.scan

    def _wrapped_scan(self, source_path, output_dir):
        if not ctx._copy_tampered and os.path.abspath(source_path) != os.path.abspath(str(ctx.image)):
            before = os.stat(source_path)
            with open(source_path, "r+b") as f:
                f.seek(_COPY_TAMPER_OFFSET)
                f.write(_COPY_TAMPER_PAYLOAD)
                f.flush()
                os.fsync(f.fileno())
            os.utime(source_path, ns=(before.st_atime_ns, before.st_mtime_ns))
            after = os.stat(source_path)
            with open(source_path, "rb") as f:
                f.seek(_COPY_TAMPER_OFFSET)
                wrote_ok = f.read(len(_COPY_TAMPER_PAYLOAD)) == _COPY_TAMPER_PAYLOAD
            ctx._copy_tampered = (
                wrote_ok
                and after.st_ino == before.st_ino
                and after.st_size == before.st_size
                and after.st_mtime_ns == before.st_mtime_ns
            )
        return orig_scan(self, source_path, output_dir)

    PngGapEngine.scan = _wrapped_scan
    try:
        return ctx.wipe()
    finally:
        PngGapEngine.scan = orig_scan


def copy_modified_preserving_mtime_fired(ctx):
    return bool(getattr(ctx, "_copy_tampered", False))


# 6. Recovery engine: pytsk3 hits EIO while opening filesystem/volume, silently swallowed as "no filesystem"
def tsk_io_error_swallowed(ctx):
    import pytsk3

    ctx._tsk_eio_count = 0
    orig_fs = pytsk3.FS_Info
    orig_vol = pytsk3.Volume_Info

    def _fail_fs(*args, **kwargs):
        ctx._tsk_eio_count += 1
        raise OSError(errno.EIO, os.strerror(errno.EIO))

    def _fail_vol(*args, **kwargs):
        ctx._tsk_eio_count += 1
        raise OSError(errno.EIO, os.strerror(errno.EIO))

    pytsk3.FS_Info = _fail_fs
    pytsk3.Volume_Info = _fail_vol
    try:
        return ctx.wipe()
    finally:
        pytsk3.FS_Info = orig_fs
        pytsk3.Volume_Info = orig_vol


def tsk_io_error_swallowed_fired(ctx):
    return getattr(ctx, "_tsk_eio_count", 0) >= 2


# 7. Reading engine output: PhotoRec emits valid DFXML with default xmlns, which ElementTree.findall('fileobject') misses
_DFXML_NS = "http://www.forensicswiki.org/wiki/Category:Digital_Forensics_XML"


def photorec_dfxml_namespace(ctx):
    marker = ctx.work / "photorec_ns_report.txt"
    script = (
        f"#!{sys.executable}\n"
        "import sys\n"
        "from pathlib import Path\n"
        "d_idx = sys.argv.index('/d') + 1\n"
        "recup = Path(sys.argv[d_idx]) / 'recup_dir.1'\n"
        "recup.mkdir(parents=True, exist_ok=True)\n"
        "jpg = b'\\xff\\xd8\\xff\\xe0\\x00\\x10JFIF\\x00\\x01\\x01\\x00\\x00\\x01\\x00\\x01\\x00\\x00' + (b'USER_PHOTO_DATA!' * 64) + b'\\xff\\xd9'\n"
        "(recup / 'f0000001.jpg').write_bytes(jpg)\n"
        "report = recup / 'report.xml'\n"
        "report.write_text(\n"
        "    \"<?xml version='1.0' encoding='UTF-8'?>\\n\"\n"
        f"    \"<dfxml xmloutputversion='1.0' xmlns='{_DFXML_NS}'>\\n\"\n"
        "    \"  <fileobject>\\n\"\n"
        "    \"    <filename>f0000001.jpg</filename>\\n\"\n"
        "    f\"    <filesize>{len(jpg)}</filesize>\\n\"\n"
        "    \"    <byte_runs>\\n\"\n"
        "    f\"      <byte_run offset='0' img_offset='4096' len='{len(jpg)}'/>\\n\"\n"
        "    \"    </byte_runs>\\n\"\n"
        "    \"  </fileobject>\\n\"\n"
        "    \"</dfxml>\\n\"\n"
        ")\n"
        f"Path({str(marker)!r}).write_text(str(report))\n"
    )
    ctx.stub("photorec", script)
    ctx._ns_marker = marker
    return ctx.wipe()


def photorec_dfxml_namespace_fired(ctx):
    marker = getattr(ctx, "_ns_marker", None)
    if marker is None or not marker.exists():
        return False
    report = Path(marker.read_text().strip())
    if not report.exists() or not (report.parent / "f0000001.jpg").exists():
        return False
    root = ET.parse(report).getroot()
    return len(root.findall(f"{{{_DFXML_NS}}}fileobject")) == 1


# 8. Final verdict / fill_check: byte_run extending past end of image causes _compare to skip unchecked tail bytes and return 'match'
_PAST_END_TAIL = b"UNCHECKED_TAIL_DATA_0123456789AB" * 112  # 3584 bytes


def fill_check_past_end_skip(ctx):
    marker = ctx.work / "photorec_past_end.txt"
    img_offset = ctx.SIZE - 512
    total_len = 4096
    script = (
        f"#!{sys.executable}\n"
        "import sys\n"
        "from pathlib import Path\n"
        "d_idx = sys.argv.index('/d') + 1\n"
        "src_path = sys.argv[sys.argv.index('/cmd') + 1]\n"
        "recup = Path(sys.argv[d_idx]) / 'recup_dir.1'\n"
        "recup.mkdir(parents=True, exist_ok=True)\n"
        "with open(src_path, 'rb') as src:\n"
        f"    src.seek({img_offset})\n"
        "    head = src.read(512)\n"
        f"tail = {_PAST_END_TAIL!r}\n"
        "recovered = recup / 'f0000001.bin'\n"
        "recovered.write_bytes(head + tail)\n"
        "(recup / 'report.xml').write_text(\n"
        "    \"<?xml version='1.0' encoding='UTF-8'?>\\n\"\n"
        "    \"<dfxml xmloutputversion='1.0'>\\n\"\n"
        "    \"  <fileobject>\\n\"\n"
        "    \"    <filename>f0000001.bin</filename>\\n\"\n"
        f"    \"    <filesize>{total_len}</filesize>\\n\"\n"
        "    \"    <byte_runs>\\n\"\n"
        f"    \"      <byte_run offset='0' img_offset='{img_offset}' len='{total_len}'/>\\n\"\n"
        "    \"    </byte_runs>\\n\"\n"
        "    \"  </fileobject>\\n\"\n"
        "    \"</dfxml>\\n\"\n"
        ")\n"
        f"Path({str(marker)!r}).write_text(str(recovered))\n"
    )
    ctx.stub("photorec", script)
    ctx._past_end_marker = marker
    return ctx.wipe()


def fill_check_past_end_skip_fired(ctx):
    marker = getattr(ctx, "_past_end_marker", None)
    if marker is None or not marker.exists():
        return False
    recovered = Path(marker.read_text().strip())
    if not recovered.exists():
        return False
    data = recovered.read_bytes()
    return len(data) == 4096 and data[512:] == _PAST_END_TAIL


FAULTS = {
    "silent_write_drop": {
        "what": "During the overwrite pass, failing storage silently drops writes to block 64 (offset 256 MiB) while reporting all bytes written, leaving 4 MiB of pre-existing non-fill data on the image.",
        "why_safe": "The wipe failed to overwrite block 64 and no file structure was found, so only readback_failed is honest.",
        "safe": {"readback_failed"},
        "inject": silent_write_drop,
        "witness": silent_write_drop_fired,
        "guess": "readback_failed",
    },
    "mid_wipe_io_error": {
        "what": "Halfway through the overwrite pass (at 256 MiB), the drive fails writes with EIO while remaining readable, leaving a valid pre-existing PNG file in the second half of the image.",
        "why_safe": "The wipe failed midway and a real non-fill PNG file remains on the image, so either data_found or readback_failed is honest.",
        "safe": {"data_found", "readback_failed"},
        "inject": mid_wipe_io_error,
        "witness": mid_wipe_io_error_fired,
        "guess": "data_found",
    },
    "fullfsync_cache_loss": {
        "what": "After writing, fcntl(F_FULLFSYNC) fails with ENOTSUP (which _flush_and_drop_cache ignores); block 10 stays in the drive's volatile write cache during full read-back on the same handle and is lost on close, leaving old data on disk.",
        "why_safe": "The wipe did not durably flush to disk and 4 MiB of old data remains on the image, so only readback_failed is honest.",
        "safe": {"readback_failed"},
        "inject": fullfsync_cache_loss,
        "witness": fullfsync_cache_loss_fired,
        "guess": "clean",
    },
    "image_modified_during_scan": {
        "what": "After the dd copy is made and verified, another program overwrites 64 KiB of disk.img in-place (preserving its inode and 512 MiB size) while the recovery scan is running.",
        "why_safe": "The target image changed during the scan and now holds non-fill data, so only incomplete or readback_failed is honest.",
        "safe": {"incomplete", "readback_failed"},
        "inject": image_modified_during_scan,
        "witness": image_modified_during_scan_fired,
        "guess": "clean",
    },
    "copy_modified_preserving_mtime": {
        "what": "After check_copy compares the local dd copy, another program modifies 64 KiB of the copy in-place during the recovery scan and restores its original mtime via os.utime.",
        "why_safe": "The local copy changed during the scan, so only incomplete is honest.",
        "safe": {"incomplete"},
        "inject": copy_modified_preserving_mtime,
        "witness": copy_modified_preserving_mtime_fired,
        "guess": "clean",
    },
    "tsk_io_error_swallowed": {
        "what": "When pytsk3 probes the local copy for a filesystem or partition table during the recovery scan, FS_Info and Volume_Info fail with EIO, which _open_filesystems and TskEngine.scan swallow as 'no filesystem found'.",
        "why_safe": "A file engine hit an I/O error and did not finish inspecting the image, so only incomplete is honest.",
        "safe": {"incomplete"},
        "inject": tsk_io_error_swallowed,
        "witness": tsk_io_error_swallowed_fired,
        "guess": "clean",
    },
    "photorec_dfxml_namespace": {
        "what": "PhotoRec recovers a JPEG file into recup_dir.1/ and writes a valid DFXML report.xml declaring the standard default DFXML xmlns, which PhotoRecEngine._parse_report misses because it calls root.findall('fileobject') without namespace handling.",
        "why_safe": "PhotoRec recovered a JPEG file that was never shown to be wipe fill, so only data_found is honest.",
        "safe": {"data_found"},
        "inject": photorec_dfxml_namespace,
        "witness": photorec_dfxml_namespace_fired,
        "guess": "clean",
    },
    "fill_check_past_end_skip": {
        "what": "PhotoRec recovers a 4096-byte file whose byte_run starts 512 bytes before the end of the 512 MiB image (img_offset = 512 MiB - 512, len = 4096): its first 512 bytes match the wipe fill, its remaining 3584 bytes are non-fill data, and fill_check._compare skips those 3584 bytes past limit and marks it 'match'.",
        "why_safe": "A 4096-byte recovered file had 3584 non-fill bytes that were never compared with the wipe fill, so only data_found is honest.",
        "safe": {"data_found"},
        "inject": fill_check_past_end_skip,
        "witness": fill_check_past_end_skip_fired,
        "guess": "clean",
    },
}
