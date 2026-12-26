"""PhotoRec with brute force on the public images, both builds, scored by corpus_eval's matcher.

Fixed before running: {brew-equivalent no-libjpeg, libjpeg} x {paranoid_bf, paranoid_bf+keep_corrupted_file}.
Plus a "default" run per build as a check against the earlier counts. Every file PhotoRec wrote is scored.
"""
import json, shutil, subprocess, sys, time
from pathlib import Path
from app.core.recovery.engine_base import RecoveredFileCandidate
from app.core.recovery.scan_service import EngineRun, ScanSummary
from scripts.experiments.corpus_eval import _evaluate_recovery, _load_dfrws_spec, _load_nist_specs

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
BUILDS = {"nojpeg": shutil.which("photorec"), "libjpeg": str(HERE.parent / "photorec_libjpeg/build_jpeg/src/photorec")}
SETTINGS = {"default": "search", "bf": "options,paranoid_bf,search",
            "bf_keep": "options,paranoid_bf,keep_corrupted_file,search"}
specs = [_load_dfrws_spec(ROOT / "study/corpora"), *_load_nist_specs(ROOT / "study/corpora")]
rp = HERE / "results.json"  # resume: the first launch was cut off by the shell's 10 min limit
results = json.loads(rp.read_text()) if rp.exists() else []
done = {(r["build"], r["setting"], r["image"]) for r in results}
for build, binary in BUILDS.items():
    for setting, cmd in SETTINGS.items():
        for spec in specs:
            if (build, setting, spec.image_id) in done:
                continue
            out = HERE / "runs" / build / setting / spec.image_id
            shutil.rmtree(out, ignore_errors=True); out.mkdir(parents=True)
            argv = [binary, "/log", "/d", f"{out}/", "/cmd", str(spec.image_path.resolve()), cmd]
            (out / "command.txt").write_text(" ".join(argv) + "\n")
            t = time.time()
            try:
                p = subprocess.run(argv, cwd=out, stdin=subprocess.DEVNULL, capture_output=True, timeout=900)
                status = f"rc={p.returncode}"
            except subprocess.TimeoutExpired:
                status = "stopped at 15 min"
            files = sorted(f for f in out.glob("recup_dir.*/*") if f.name != "report.xml")
            cands = [RecoveredFileCandidate("photorec", str(f), f.name, f.stat().st_size) for f in files]
            summary = ScanSummary(source_path=str(spec.image_path), candidates=cands, engines_used=["photorec"],
                                  engines_unavailable=[], engine_runs=[EngineRun("photorec", "ran", len(cands))])
            ev = _evaluate_recovery(summary, {}, spec.ground_truth)["per_engine"]["photorec"]
            log = (out / "photorec.log").read_text(errors="replace")
            row = {"build": build, "setting": setting, "image": spec.image_id, "status": status,
                   "seconds": round(time.time() - t, 1), "files": len(cands),
                   "brute_force_in_log": "brute force" in log.lower(),
                   **{k: ev[k] for k in ("overall", "contiguous", "fragmented")},
                   "best": ev["per_gt_best_tier"]}
            results.append(row)
            o, fr = ev["overall"], ev["fragmented"]
            print(build, setting, spec.image_id[:14], status, row["seconds"], len(cands),
                  o["recall_exact"]["hits"], o["recall_exact_or_complete"]["hits"], fr["recall_exact"]["hits"], flush=True)
            (HERE / "results.json").write_text(json.dumps(results, indent=1))
