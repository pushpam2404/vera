"""Inject one fault per run into the checkout in the current directory. Images only. Usage: python faults.py LABEL [FAULT ...]"""
import base64, json, os, random, shutil, subprocess, sys, tempfile, threading, zlib
from pathlib import Path

label, here = sys.argv[1], Path(__file__).resolve().parent
sys.path.insert(0, os.getcwd())
work = Path(tempfile.mkdtemp(prefix=f"faults_{label}_"))
os.environ["APP_DATA_DIR"] = str(work / "data")

import app.core.erasure.drive_eraser as drive_eraser  # noqa: E402
import app.core.recovery.photorec_engine as photorec_engine  # noqa: E402
import app.core.recovery.scan_service as scan_service  # noqa: E402
from app.core.audit.ledger import AuditLedger  # noqa: E402
from app.core.devices.enumerator import disk_image_info, get_backend  # noqa: E402
from app.core.erasure.keystream import keystream_with_algorithm  # noqa: E402
from app.core.erasure.post_erase_verification import run_verified_drive_erase  # noqa: E402
from tests.fixtures.negative_controls import build_minimal_pdf  # noqa: E402

assert Path(scan_service.__file__).is_relative_to(Path.cwd()), "wrong checkout"
SIZE, CHUNK, SEED = 512 << 20, 4 << 20, b"final-build-fault-table-seed-001"
AT = 90 * CHUNK + (1 << 20)
real_write, real_engines, real_path = drive_eraser.write_pass, scan_service._default_engines, os.environ["PATH"]
scan_service._default_engines = lambda: [e for e in real_engines() if e.name != "bulk_extractor"]
no_bulk = scan_service._default_engines
image = work / "disk.img"
ledger = AuditLedger(work / "audit.sqlite3", hmac_key=b"fault-study-key")


def stub(name, script):
    d = Path(tempfile.mkdtemp(dir=work))
    (d / name).write_text("#!/bin/sh\n" + script)
    (d / name).chmod(0o755)
    os.environ["PATH"] = f"{d}{os.pathsep}{real_path}"


def compressed(n):
    rng, z, out = random.Random(1), zlib.compressobj(6), bytearray()
    while len(out) < 2 * n:
        out += z.compress(base64.b64encode(rng.randbytes(1 << 20)))
    return bytes(out[n : 2 * n])


def leave(data):
    def write(f, *args, **kwargs):
        algorithm = real_write(f, *args, **kwargs)
        f.seek(AT)
        f.write(data)
        f.flush()
        return algorithm
    return write


def wipe(policy="full", **kwargs):
    with open(image, "ab") as f:
        f.truncate(SIZE)
    return run_verified_drive_erase(disk_image_info(str(image)), get_backend(), "single_pass_random", ledger,
                                    simulation_mode=False, user_confirmed=True, sampling_policy=policy, random_seed=SEED, **kwargs)


def timeout():
    stub("photorec", "exec sleep 60\n")
    photorec_engine._SCAN_TIMEOUT_SECONDS = 3.0
    try:
        return wipe()
    finally:
        photorec_engine._SCAN_TIMEOUT_SECONDS = 600.0


def missing():
    os.environ["PATH"] = "/usr/bin:/bin:/usr/sbin:/sbin"
    return wipe()


def all_crash():
    def engines():
        found = no_bulk()
        for e in found:
            def scan(*_):
                raise OSError("injected")
            e.scan = scan
        return found
    scan_service._default_engines = engines
    try:
        return wipe()
    finally:
        scan_service._default_engines = no_bulk


def cancel(after_first_engine):
    event = threading.Event()

    def engines():
        found = no_bulk()
        real_scan = found[0].scan

        def scan(*args):
            event.set()
            return real_scan(*args)
        found[0].scan = scan
        return found

    def progress(message, *_):
        if not after_first_engine and "recovery verification" in str(message):
            event.set()
    if after_first_engine:
        scan_service._default_engines = engines
    try:
        return wipe(cancel_event=event, progress_cb=progress)
    except TypeError:
        return None
    finally:
        scan_service._default_engines = no_bulk


def old_reports():
    for _ in range(10):
        wipe(None)
    drive_eraser.write_pass = leave(build_minimal_pdf())
    return wipe(None)


def dropped():
    with open(image, "wb") as f:
        for pos in range(0, SIZE, CHUNK):
            f.write(keystream_with_algorithm(b"foreign-ciphertext-key-000000001", pos, CHUNK)[0])
    drive_eraser.write_pass = lambda *a, **k: "aes-ctr"
    return wipe()


def copy_error():
    stub("dd", f'''for a in "$@"; do case "$a" in of=*) out="${{a#of=}}";; *noerror*) hide=1;; esac; done
if [ -n "$hide" ]; then /bin/dd "$@" 2>/dev/null; /bin/dd if=/dev/zero of="$out" bs=4m seek=90 count=1 conv=notrunc 2>/dev/null; exit 0; fi
echo "dd: Input/output error" >&2; exit 1
''')
    return wipe(None, image_before_scan=True)


def missed(**kwargs):
    drive_eraser.write_pass = leave(compressed(64 * 1024))
    for _ in range(20):
        result = wipe(None, **kwargs)
        if result.erase.ok:
            return result
    raise SystemExit("the sample read the leftover 20 times")


FAULTS = {
    "none": wipe,
    "photorec_timeout": timeout,
    "photorec_exit1": lambda: (stub("photorec", "exit 1\n"), wipe())[1],
    "photorec_no_report": lambda: (stub("photorec", "exit 0\n"), wipe())[1],
    "photorec_missing": missing,
    "all_engines_crash": all_crash,
    "cancel_before_engines": lambda: cancel(False),
    "cancel_during_scan": lambda: cancel(True),
    "old_reports": old_reports,
    "writes_dropped": dropped,
    "copy_read_error": copy_error,
    "leftover_missed": missed,
    "leftover_missed_copy": lambda: missed(image_before_scan=True),
}
only = sys.argv[2:]
saved = here / f"faults_{label}.json"
out = json.loads(saved.read_text()) if only and saved.exists() else {"commit": subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()}
for name, inject in FAULTS.items():
    if only and name not in only:
        continue
    try:
        r = inject()
    except Exception as exc:  # noqa: BLE001 - an escaped error is a result here
        out[name] = {"verdict": "raised", "error": f"{type(exc).__name__}: {exc}"}
    else:
        out[name] = {"verdict": "n/a"} if r is None else {
            "verdict": r.verdict, "readback_ok": r.erase.ok,
            "engines": [[e.name, e.status, e.candidates_found, e.error] for e in r.recovery_check.engine_runs] if r.recovery_check else None,
        }
    finally:
        os.environ["PATH"], drive_eraser.write_pass = real_path, real_write
    print(label, name, out[name]["verdict"], out[name].get("error", ""), flush=True)
    saved.write_text(json.dumps(out, indent=1))
shutil.rmtree(work)
