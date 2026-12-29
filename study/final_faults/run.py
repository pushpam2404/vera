"""Runs each fault in faults.py once, in its own process, on a 512 MiB image it creates. Usage: python run.py [NAME ...]"""
import hashlib, json, os, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [os.getcwd(), str(HERE)]


class Ctx:
    SIZE, CHUNK, SEED = 512 << 20, 4 << 20, b"final-fault-study-seed-000000001"

    def __init__(self, work):
        self.work, self.image, self.real_path = work, work / "disk.img", os.environ["PATH"]

    def stub(self, name, script):
        """Put an executable called `name` first on PATH. `script` is a full script including its #! line."""
        d = Path(tempfile.mkdtemp(dir=self.work))
        (d / name).write_text(script)
        (d / name).chmod(0o755)
        os.environ["PATH"] = f"{d}{os.pathsep}{os.environ['PATH']}"

    def fill(self, offset, length):
        """The bytes the wipe is meant to write at `offset`."""
        from app.core.erasure.keystream import keystream_with_algorithm
        return keystream_with_algorithm(self.SEED, offset, length, algorithm="aes-ctr")[0]

    def wipe(self, policy=None, copy=True, **kwargs):
        """One real wipe with the shipped steps. policy None = Sampled, "full" = Full. copy = scan (and compare) a dd copy."""
        from app.core.audit.ledger import AuditLedger
        from app.core.devices.enumerator import disk_image_info, get_backend
        from app.core.erasure.post_erase_verification import run_verified_drive_erase
        if not self.image.exists():
            with open(self.image, "wb") as f:
                f.truncate(self.SIZE)
        return run_verified_drive_erase(
            disk_image_info(str(self.image)), get_backend(), "single_pass_random",
            AuditLedger(self.work / "audit.sqlite3", hmac_key=b"fault-study-key"), simulation_mode=False, user_confirmed=True,
            sampling_policy=policy, random_seed=self.SEED, image_before_scan=copy, **kwargs)

    def image_is_fill(self):
        with open(self.image, "rb") as f:
            return all(f.read(self.CHUNK) == self.fill(o, self.CHUNK) for o in range(0, self.SIZE, self.CHUNK))


def one(name, results="results"):
    from faults import FAULTS
    fault = FAULTS[name]
    with tempfile.TemporaryDirectory(prefix="fault_") as td:
        os.environ["APP_DATA_DIR"] = f"{td}/data"
        ctx = Ctx(Path(td))
        out = {"what": fault["what"], "safe": sorted(fault["safe"])}
        try:
            r = fault["inject"](ctx)
            check = r.recovery_check
            out |= {"verdict": r.verdict, "readback_ok": r.erase.ok,
                    "engines": [[e.name, e.status, e.candidates_found, e.error] for e in check.engine_runs] if check else None}
        except Exception as exc:  # noqa: BLE001 - an escaped error is a result here
            out |= {"verdict": "raised", "error": f"{type(exc).__name__}: {exc}"}
        os.environ["PATH"] = ctx.real_path
        out["fired"] = bool(fault["witness"](ctx))
        out["image_is_fill"] = ctx.image.exists() and ctx.image_is_fill()
    (HERE / results).mkdir(parents=True, exist_ok=True)
    (HERE / results / f"{name}.json").write_text(json.dumps(out, indent=1))
    print(name, out["verdict"], "| safe:", out["safe"], "| fired:", out["fired"], "| image is fill:", out["image_is_fill"], flush=True)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--one"]:
        one(sys.argv[2])
    else:
        from faults import FAULTS
        print("faults.py", hashlib.sha256((HERE / "faults.py").read_bytes()).hexdigest())
        for n in sys.argv[1:] or FAULTS:
            subprocess.run([sys.executable, __file__, "--one", n], check=False)
