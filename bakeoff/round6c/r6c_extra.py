"""Round 6c supplementary Brutha arms (same reader + judge as r6_read.py, same output file):
  <system>@8kn     the NATIVE (limit 10) reply cut to 8,000 chars, all 62 questions. Brutha's ranking changes with
                   `limit` (the limit-50 top 10 equals the limit-10 top 10 for only 4/62 questions), so round 6's
                   rule (8k = pad reply cut) is reported as the main row and this one alongside it.
  <system>@native  the native reply uncut (60,000-char reader cap), the 42 original questions: reproduces round 5's
                   brutha-docs+tool+hits arm (71.6) on the rebuilt store. (r6_read.py already does the 20 new ones.)
    python -I r6c_extra.py <system> [workers]
"""
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from bakeoff import common
from bakeoff.judge import grade

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "round6"))  # round 6's r6_read.py, unchanged
import r6_read  # noqa: E402


def main():
    system = sys.argv[1]
    workers = int(sys.argv[2]) if len(sys.argv) > 2 else 3
    qs = {q["id"]: q for q in common.questions()}
    nat = r6_read.load(common.DATA / "ctx" / f"{system}@native.jsonl")
    done = set()
    if r6_read.OUT.exists():
        for line in open(r6_read.OUT):
            r = json.loads(line)
            if r["label"] != "ERROR":
                done.add((r["arm"], r["qid"]))
    jobs = []
    for qid, q in qs.items():
        if qid not in nat:
            continue
        jobs.append((f"{system}@8kn", q, nat[qid]["context"][:8000]))
        if not qid.startswith("N"):
            jobs.append((f"{system}@native", q, nat[qid]["context"]))
    jobs = [j for j in jobs if (j[0], j[1]["id"]) not in done]
    print(f"{system}: {len(jobs)} extra jobs", flush=True)

    def run(j):
        arm, q, ctx = j
        ans = common.reader(arm, q["question"], ctx or "(no memory available)")
        g = grade(q, ans)
        rec = {"system": system, "arm": arm, "qid": q["id"], "category": q["category"], "context_chars": len(ctx),
               "answer": ans, "label": g.get("label"), "why": g.get("why", "")}
        with r6_read._lock, open(r6_read.OUT, "a") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        print(f"{arm} {q['id']} {rec['label']}", flush=True)

    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(run, jobs))


if __name__ == "__main__":
    main()
