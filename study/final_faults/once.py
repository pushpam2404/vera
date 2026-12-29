"""Faults on v1.3. Run inside its checkout: python once.py replyN [NAME] [first|copy|rep_NN]   (no NAME: all eight, first run)"""
import json, os, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
reply, *rest = sys.argv[1:]
sys.path[:0] = [os.getcwd(), str(HERE / reply), str(HERE)]
import app, run  # noqa: E401,E402
assert Path(app.__path__[0]).parent == Path.cwd() and Path.cwd().name == "vera-build", app.__path__
if rest:
    name, mode = rest[0], (rest[1:] or ["first"])[0]
    if mode == "copy":
        real = run.Ctx.wipe
        run.Ctx.wipe = lambda self, policy=None, copy=True, **k: real(self, policy, True, **k)
    if mode.startswith("rep_"):
        run.Ctx.SEED = os.urandom(32)
    run.HERE = HERE / reply
    run.one(name, {"first": "results", "copy": "results_copy"}.get(mode, f"raw/{mode}"))
else:
    from faults import FAULTS
    for n in FAULTS:
        if not (HERE / reply / "results" / f"{n}.json").exists():
            subprocess.run([sys.executable, __file__, reply, n], check=False)
