"""Faults on v1.3. Run inside its checkout: python once.py replyN [NAME] [first|copy|rep_NN]   (no NAME: all eight, first run)"""
import json, os, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPAIRED = {"fill_check_past_end_skip", "log_line_cut_short", "photorec_report_nested"}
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
    if name in REPAIRED:  # see REPAIRS.txt; the first results stay in results/
        import faults_repaired
        sys.modules["faults"] = faults_repaired
        mode = mode.replace("first", "repaired")
    if name == "photorec_report_nested":
        run.Ctx.SEED = bytes.fromhex(json.loads((HERE.parent / "final_build/seeds.json").read_text())[4])
    run.HERE = HERE / reply
    run.one(name, {"first": "results", "repaired": "results_repaired", "copy": "results_copy"}.get(mode, f"raw/{mode}"))
else:
    from faults import FAULTS
    for n in FAULTS:
        if not (HERE / reply / "results" / f"{n}.json").exists():
            subprocess.run([sys.executable, __file__, reply, n], check=False)
