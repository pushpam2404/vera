"""Each old new-fault once on v1.3, results in results_v1.3 folders. Run inside a checkout: python once.py [round1 | copy | round2]"""
import os, subprocess, sys
from pathlib import Path

STUDY = Path(__file__).resolve().parent.parent
mode, *name = sys.argv[1:]
sys.path[:0] = [os.getcwd(), str(STUDY / ("unseen_faults_2" if mode == "round2" else "unseen_faults"))]
import app, run  # noqa: E401,E402
assert Path(app.__path__[0]).parent == Path.cwd() and Path.cwd().name == "vera-build", app.__path__
if name:
    if mode == "copy":
        import run_copy
        run.Ctx = run_copy.CopyCtx
    run.one(name[0], "results_copy_v1.3" if mode == "copy" else "results_v1.3")
else:
    from faults import FAULTS
    if mode == "copy":
        from run_copy import FIVE as FAULTS
    for n in FAULTS:
        subprocess.run([sys.executable, __file__, mode, n], check=True)
