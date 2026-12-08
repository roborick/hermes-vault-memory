"""Round 6 reader + Haiku judge over captured contexts (items 1 and 3).

  python -I r6_read.py <system> [workers]
Reads data/ctx/<system>@pad.jsonl (and @native.jsonl). Arms written to results/r6_answers.jsonl:
  <system>@8k   pad context cut to the first 8,000 chars   (all 62 questions)
  <system>@33k  pad context cut to the first 33,000 chars  (all 62 questions)
  <system>@native  the system's default-depth context, uncut (20 new questions only; the 42 already have it)
For systems with their own answer (native_answer in the native capture), arm <system>@own is graded too (new 20).
Same READER_SYSTEM prompt and judge prompt as rounds 3-5. Resume-safe (skips (arm, qid) already graded).
"""
import json
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

from bakeoff import common
from bakeoff.judge import grade

OUT = common.RESULTS / "r6_answers.jsonl"
BUDGETS = {"8k": 8000, "33k": 33000}
_lock = threading.Lock()


def load(p):
    try:
        return {json.loads(l)["qid"]: json.loads(l) for l in open(p)}
    except FileNotFoundError:
        return {}


def main():
    system = sys.argv[1]
    workers = int(sys.argv[2]) if len(sys.argv) > 2 else 4
    qs = {q["id"]: q for q in common.questions()}
    pad = load(common.DATA / "ctx" / f"{system}@pad.jsonl")
    nat = load(common.DATA / "ctx" / f"{system}@native.jsonl")
    done = set()
    if OUT.exists():
        for l in open(OUT):
            r = json.loads(l)
            if r["label"] != "ERROR":
                done.add((r["arm"], r["qid"]))
    jobs = []
    for qid, q in qs.items():
        if system.endswith("+fit"):  # MemBukkit budget-fit: a separate capture per budget (see mb_budgetfit.py)
            for b, n in BUDGETS.items():
                fit = load(common.DATA / "ctx" / f"{system}@{b}.jsonl")
                if qid in fit:
                    jobs.append((f"{system}@{b}", q, fit[qid]["context"][:n], None))
            continue
        if qid in pad:
            for b, n in BUDGETS.items():
                jobs.append((f"{system}@{b}", q, pad[qid]["context"][:n], None))
        if qid.startswith("N") and qid in nat:
            jobs.append((f"{system}@native", q, nat[qid]["context"], None))
            na = nat[qid].get("native_answer")
            if na and (isinstance(na, str) or (isinstance(na, dict) and na.get("text"))):  # only real answers (session_search puts query metadata here)
                jobs.append((f"{system}@own", q, None, na.get("text") if isinstance(na, dict) else str(na)))
    jobs = [j for j in jobs if (j[0], j[1]["id"]) not in done]
    print(f"{system}: {len(jobs)} jobs", flush=True)

    def run(j):
        arm, q, ctx, own = j
        if own is not None:
            ans = own
        else:
            ans = common.reader(arm, q["question"], ctx or "(no memory available)")
        g = grade(q, ans)
        rec = {"system": system, "arm": arm, "qid": q["id"], "category": q["category"],
               "context_chars": len(ctx) if ctx is not None else None, "answer": ans,
               "label": g.get("label"), "why": g.get("why", "")}
        with _lock, open(OUT, "a") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        print(f"{arm} {q['id']} {rec['label']}", flush=True)

    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(run, jobs))


if __name__ == "__main__":
    main()
