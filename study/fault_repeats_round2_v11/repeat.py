"""Repeat the fault runs with fresh wipe seeds. Run inside a checkout of the build: python repeat.py known LABEL N | new N | copy N | round2 N"""
import json, os, re, subprocess, sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
STUDY = HERE.parent
RAW = HERE / "raw"


def known(label, rep):
    seed = os.urandom(32)
    source = (STUDY / "final_build/faults.py").read_text()
    changed = source.replace('b"final-build-fault-table-seed-001"', repr(seed))
    assert changed != source
    script = RAW / f"faults_{label}_{rep:02d}.py"
    script.write_text(changed)
    subprocess.run([sys.executable, script, f"{label}_{rep:02d}"], check=True)
    result = RAW / f"faults_{label}_{rep:02d}.json"
    result.write_text(json.dumps({"seed": seed.hex()} | json.loads(result.read_text()), indent=1))
    script.unlink()


ROUND2 = STUDY / "unseen_faults_2"


def new_one(name, mode, rep):
    sys.path[:0] = [str(ROUND2 if mode == "round2" else STUDY / "unseen_faults")]
    import run
    import app
    assert Path(app.__path__[0]).parent == Path.cwd() and Path.cwd().name == "vera-build", app.__path__
    if mode == "copy":
        import run_copy
        run.Ctx = run_copy.CopyCtx
    run.HERE, run.Ctx.SEED = RAW, os.urandom(32)
    run.one(name, f"{mode}_{rep:02d}")
    result = RAW / f"{mode}_{rep:02d}" / f"{name}.json"
    result.write_text(json.dumps({"seed": run.Ctx.SEED.hex()} | json.loads(result.read_text()), indent=1))


def summary():
    cells = {}
    for f in sorted(RAW.glob("faults_*.json")):
        label = f.stem.split("_")[1]
        for name, r in json.loads(f.read_text()).items():
            if isinstance(r, dict):
                cells.setdefault(f"{label} {name}", Counter())[r["verdict"]] += 1
    for f in sorted(RAW.glob("*_[0-9][0-9]/*.json")):
        r = json.loads(f.read_text())
        key = r["verdict"] + ("" if r["fired"] else " (did not fire)")
        cells.setdefault(f"{re.sub('_[0-9]+$', '', f.parent.name)} {f.stem}", Counter())[key] += 1
    (HERE / "summary.json").write_text(json.dumps(cells, indent=1))
    for cell, counts in cells.items():
        print(cell, dict(counts))


if __name__ == "__main__":
    RAW.mkdir(exist_ok=True)
    mode, *args = sys.argv[1:]
    if mode == "summary":
        summary()
    elif mode == "known":
        for i in range(int(args[1])):
            if not (RAW / f"faults_{args[0]}_{i:02d}.json").exists():
                known(args[0], i)
    elif mode == "one":
        new_one(args[0], args[1], int(args[2]))
    else:
        sys.path[:0] = [os.getcwd(), str(ROUND2 if mode == "round2" else STUDY / "unseen_faults")]
        from faults import FAULTS
        if mode == "copy":
            from run_copy import FIVE as FAULTS
        for i in range(int(args[0])):
            for name in FAULTS:
                if not (RAW / f"{mode}_{i:02d}" / f"{name}.json").exists():
                    subprocess.run([sys.executable, __file__, "one", name, mode, str(i)], check=True)
