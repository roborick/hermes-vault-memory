"""Round-4 scale test for YantrikDB: append the first N filler rows to a COPY of the 1x hook-replayed store.

    HERMES_HOME=<copied home> python -m bakeoff.scale_yantrikdb <filler.jsonl> --rows N --out <build.json>

The real corpus stays exactly as the Hermes hooks stored it. Filler goes in through the plugin's own embedded client
(`remember`, default importance, plugin namespace): one record per filler memory, one per turn of a filler session.
This skips per-session `think` consolidation, which would take hours at 100k+ items; the report says so.
Stats come from the engine's own API, never from a second SQLite library (README corruption warning).
"""
from __future__ import annotations

import argparse
import json
import os
import time


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("filler")
    ap.add_argument("--rows", type=int, required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    home = os.environ["HERMES_HOME"]
    from bakeoff.replay import _isolate

    _isolate(home)
    from plugins.memory import load_memory_provider

    p = load_memory_provider("yantrikdb")
    assert p is not None
    p.initialize("scale-filler", platform="cli", hermes_home=home, agent_context="primary")
    c, ns = p._client, p._namespace
    before = c.stats(namespace=ns)
    t0 = time.time()
    n = recs = backoffs = 0
    with open(a.filler) as f:
        for line in f:
            if n >= a.rows:
                break
            r = json.loads(line)
            for i, (_role, txt) in enumerate(r["turns"]):
                while True:  # the engine's own backpressure: "ingest queue full ... retry after 100ms"
                    try:
                        c.remember(txt, namespace=ns, idempotency_key=f"{r['id']}:{i}")
                        break
                    except Exception as e:  # noqa: BLE001
                        if "queue full" not in str(e):
                            raise
                        backoffs += 1
                        time.sleep(0.1)
                recs += 1
            n += 1
            if n % 2000 == 0:
                print(n, recs, round(time.time() - t0, 1), flush=True)
    secs = time.time() - t0
    after = c.stats(namespace=ns)
    p.shutdown()
    db = [os.path.join(home, x) for x in os.listdir(home) if x.startswith("yantrikdb")]
    res = {"filler_rows": n, "records_written": recs, "write_secs": round(secs, 1),
           "queue_full_backoffs": backoffs, "records_per_sec": round(recs / secs, 1) if secs else None, "stats_before": before, "stats_after": after,
           "disk_bytes": {os.path.basename(x): os.path.getsize(x) for x in db if os.path.isfile(x)}}
    json.dump(res, open(a.out, "w"), indent=1, default=str)
    print(json.dumps(res, default=str)[:1500])


if __name__ == "__main__":
    main()
