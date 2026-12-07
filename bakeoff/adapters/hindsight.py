"""Hindsight (vectorize-io, local embedded mode) adapter for the memory bake-off.

Daemon: bakeoff/stacks/hindsight_daemon.sh start  (API on 127.0.0.1:8890, pg0 + local models, LLM tag 'hindsight')
Usage:  python -m bakeoff.adapters.hindsight smoke | ingest | ask | drain | footprint
"""
import json
import subprocess
import sys
import time
import urllib.request
from datetime import UTC, datetime

from hindsight_client import Hindsight

from bakeoff import common  # noqa: E402

API = "http://127.0.0.1:8890"
DATA = common.DATA / "hindsight"
SYSTEM = "hindsight"


def client():
    return Hindsight(base_url=API, timeout=900.0)


def http(path, method="GET", body=None):
    req = urllib.request.Request(API + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read() or b"null")


def iso(ts):
    return datetime.fromtimestamp(ts, tz=UTC).isoformat()


def retain_episode(hs, bank, ep, retain_async):
    return hs.retain(bank, ep["text"], timestamp=iso(ep["ts"]),
                     context=f"{ep['kind']} {ep['doc']}: {ep.get('title') or ''}".strip(),
                     document_id=f"ep{ep['n']:04d}-{ep['doc']}"[:200],
                     metadata={"kind": ep["kind"], "doc": str(ep["doc"]), "date": str(ep.get("date"))},
                     retain_async=retain_async)


def pending(bank):
    """Count unfinished async operations (retain + consolidation etc.) for the bank."""
    tot = {}
    for st in ("pending", "processing"):
        d = http(f"/v1/default/banks/{bank}/operations?status={st}&limit=100")
        tot[st] = d.get("total", len(d.get("operations", [])))
    return tot


def failed_ops(bank):
    d = http(f"/v1/default/banks/{bank}/operations?status=failed&limit=100")
    return d


def drain(bank, poll=20, log_every=60):
    t0 = time.time(); last = 0
    while True:
        p = pending(bank)
        if p["pending"] + p["processing"] == 0:
            # double check after a short pause (consolidation can be enqueued right after retain completes)
            time.sleep(10)
            p = pending(bank)
            if p["pending"] + p["processing"] == 0:
                return time.time() - t0
        if time.time() - last > log_every:
            print(f"[drain {time.time()-t0:7.0f}s] {p}", flush=True); last = time.time()
        time.sleep(poll)


def ingest(bank="bakeoff", limit=None, retain_async=True):
    hs = client()
    log = common.IngestLog(SYSTEM if bank == "bakeoff" else f"{SYSTEM}_{bank}")
    t0 = time.time()
    for i, ep in enumerate(common.episodes()):
        if limit and i >= limit:
            break
        t = time.time(); err = None
        for attempt in range(3):
            try:
                retain_episode(hs, bank, ep, retain_async); err = None; break
            except Exception as e:  # transient -> retry
                err = e; time.sleep(5 * (attempt + 1))
        log.add(ep["n"], time.time() - t, ok=err is None, err=err)
        if i % 25 == 0:
            print(f"submitted {i+1} eps, {time.time()-t0:.0f}s, last err={err}", flush=True)
            log.save(phase="submitting")
    submit_secs = time.time() - t0
    log.save(phase="draining", submit_secs=round(submit_secs, 1))
    drain_secs = drain(bank) if retain_async else 0.0
    f = failed_ops(bank)
    log.save(phase="done", mode="async retain (retain_async=True), submitted in episode order",
             submit_secs=round(submit_secs, 1), drain_secs=round(drain_secs, 1),
             failed_operations=f.get("total"), failed_examples=[{k: o.get(k) for k in ("id", "task_type", "error_message")}
                                                                 for o in f.get("operations", [])[:10]],
             bank_stats=http(f"/v1/default/banks/{bank}/stats"))
    print("ingest done", submit_secs, drain_secs, "failed ops:", f.get("total"), flush=True)


def fmt_results(resp):
    lines = []
    for r in resp.results:
        d = r.to_dict() if hasattr(r, "to_dict") else dict(r)
        when = d.get("occurred_start") or d.get("mentioned_at") or ""
        lines.append(f"[{d.get('type')}] {when[:10] if when else ''} {d.get('text')}".strip())
    return "\n".join(lines)


def ask(bank="bakeoff", limit=None, out_system=SYSTEM):
    hs = client()
    qs = common.questions()[:limit] if limit else common.questions()
    for i, q in enumerate(qs):
        t = time.time()
        try:
            ctx = fmt_results(hs.recall(bank, q["question"]))
        except Exception as e:
            ctx = f"RECALL ERROR: {e}"
        rsecs = time.time() - t
        t = time.time()
        try:
            na = {"text": hs.reflect(bank, q["question"]).text, "secs": None}
        except Exception as e:
            na = {"text": f"REFLECT ERROR: {e}", "secs": None}
        na["secs"] = round(time.time() - t, 2)
        rec = common.answer_with_reader(out_system, q, ctx, rsecs, native_answer=na)
        print(f"{i+1}/{len(qs)} {q['id']} recall={rsecs:.1f}s reflect={na['secs']}s ctx={len(ctx)} -> {rec['answer'][:100]!r}", flush=True)


def footprint():
    ps = subprocess.run(["ps", "-axo", "pid,rss,command"], capture_output=True, text=True).stdout.splitlines()
    procs = [l for l in ps if ("hindsight-api" in l or "data/hindsight/home" in l or "pg0" in l) and "grep" not in l]
    rss = sum(int(l.split()[1]) for l in procs) / 1024
    du = subprocess.run(["du", "-sk", str(DATA)], capture_output=True, text=True).stdout.split()[0]
    sub = subprocess.run(f"du -sk {DATA}/home/* {DATA}/home/.* 2>/dev/null", shell=True, capture_output=True, text=True).stdout
    d = {"rss_mb_total": round(rss, 1), "procs": [l[:160] for l in procs], "disk_mb_data_dir": round(int(du) / 1024, 1), "du_breakdown_kb": sub}
    print(json.dumps(d, indent=1))
    return d


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "smoke":
        hs = client()
        ingest("smoke", limit=3)
        ask("smoke", limit=1, out_system="hindsight_smoke")
    elif cmd == "ingest":
        ingest("bakeoff")
    elif cmd == "drain":
        print(drain(sys.argv[2] if len(sys.argv) > 2 else "bakeoff"))
    elif cmd == "ask":
        ask("bakeoff")
    elif cmd == "footprint":
        json.dump(footprint(), open(common.RESULTS / "hindsight_footprint.json", "w"), indent=1)
