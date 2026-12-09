"""Snapshot of every LongMemEval bank on the l4 API -> logs/lme_snap.jsonl (one line per call)."""
import json
import os
import time
import urllib.request

ids = json.load(open(os.environ.get("R7", ".") + "/lme/subset10.json"))["ids"]
rows = {}
for q in ids:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:19304/v1/default/banks/lme-{q}/stats", timeout=20) as r:
            d = json.load(r)
        rows[q] = [d["total_documents"], d["total_nodes"], d["pending_consolidation"], d["total_observations"],
                   d["operations_by_status"].get("pending", 0) + d["operations_by_status"].get("processing", 0),
                   d["operations_by_status"].get("failed", 0)]
    except Exception as e:
        rows[q] = str(e)[:80]
rec = {"ts": int(time.time()), "docs_nodes_pendcons_obs_liveops_failed": rows}
open(os.environ.get("R7", ".") + "/logs/lme_snap.jsonl", "a").write(json.dumps(rec) + "\n")
print(json.dumps(rec))
