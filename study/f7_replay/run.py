"""Replay the engine results logged on the USB stick (H2, H3; 2026-12-04) through today's verdict rule. No new scan."""
import json, sqlite3
from pathlib import Path
from app.core.recovery.scan_service import EngineRun, ScanSummary
c = sqlite3.connect("file:data/audit_ledger.sqlite3?mode=ro", uri=True)
out = []
for run, eid in (("H2", 2), ("H3", 5)):
    p = json.loads(c.execute("select payload from " + next(t for (t,) in c.execute("select name from sqlite_master where type='table'") if any(x[1] == "payload" for x in c.execute(f"pragma table_info({t})"))) + " where entry_id=?", (eid,)).fetchone()[0])
    old = json.loads(c.execute("select payload from " + next(t for (t,) in c.execute("select name from sqlite_master where type='table'") if any(x[1] == "payload" for x in c.execute(f"pragma table_info({t})"))) + " where entry_id=?", (eid + 1,)).fetchone()[0])
    runs = [EngineRun(e["name"], e["status"], e["candidates_found"], e.get("error")) for e in p["engine_runs"]]
    file_hits = [x for x in p["candidates"] if x["source_engine"] != "bulk_extractor"]
    assert not file_hits
    s = ScanSummary(source_path="replay", candidates=[], engines_used=p["engines_used"], engines_unavailable=p["engines_unavailable"], engine_runs=runs)
    out.append(dict(run=run, entry=eid, engines=[(r.name, r.status, r.candidates_found) for r in runs], verdict_then=old["verdict"], verdict_now=s.erase_verdict))
Path(__file__).with_name("result.json").write_text(json.dumps(out, indent=1))
print(json.dumps(out, indent=1))
