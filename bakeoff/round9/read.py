"""Round 9 (pairs): compose each arm from captured components, then read and judge with the unchanged prompts.

  python -I -m bakeoff.round9.read <r6|r7|probes> [workers] [arm ...]

Components (captured per question, one new chat each, in $BAKEOFF_DIR/data/ctx/):
  honcho@native+sysblock        Honcho plugin, live config: system block + per-turn injection (replay.py ask --system-block)
  honcho-ctx8k@native+sysblock  the same with contextTokens 8000 (sensitivity: the live 2000 truncates the peer card away)
  vault@native                  vault-memory BM25 search, top 8 (round 6 r6_baselines_cap.py, native depth)
  brutha-primer@native          Brutha primer() at chat start + playbooks the agent chose to load (primer_cap.py)
  brutha-char+tool+hits@native  Brutha memory_search, limit 10, hits only, on the store with the Character (pair store)
  brutha-turn+tool+hits@native  the same search on round 8b's per-turn store without a Character (the 8b arm)
Arms: pairs put the always-present profile first and the lookup result after it, as a chat would see them. The total
is cut at 60,000 chars (the native reader cap of rounds 6-8); the cut can only drop the tail of the lookup.
Recall latency of a pair = the sum of its components (they run one after the other in a chat).
Output: $BAKEOFF_DIR/results/r9_answers.jsonl (private: answers can quote the history). Resume-safe.
"""
import json
import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

from bakeoff import common

CAP = 60000
ARMS = {
    "honcho+vault": [("honcho@native+sysblock", ""), ("vault@native", "[vault_search tool result]\n")],
    "brutha-primer+search": [("brutha-primer@native", ""),
                             ("brutha-char+tool+hits@native", "[memory_search tool result]\n")],
    "vault": [("vault@native", "")],
    "honcho": [("honcho@native+sysblock", "")],
    "brutha-search": [("brutha-turn+tool+hits@native", "")],
    "brutha-primer": [("brutha-primer@native", "")],  # diagnostic: the profile half of the Brutha pair alone
    "control": [],
    # sensitivity: contextTokens 8000 so the peer card survives the plugin's truncation (live config cuts it)
    "honcho-ctx8k+vault": [("honcho-ctx8k@native+sysblock", ""), ("vault@native", "[vault_search tool result]\n")],
    "honcho-ctx8k": [("honcho-ctx8k@native+sysblock", "")],
}
OUT = common.RESULTS / "r9_answers.jsonl"
_lock = threading.Lock()


def load(name):
    p = common.DATA / "ctx" / f"{name}.jsonl"
    try:
        return {json.loads(line)["qid"]: json.loads(line) for line in open(p)}
    except FileNotFoundError:
        return {}


def compose(arm, qid, comps):
    parts, secs = [], 0.0
    for name, label in ARMS[arm]:
        rec = comps[name].get(qid)
        if rec is None:
            return None
        secs += rec["recall_secs"]
        if rec["context"]:
            parts.append(label + rec["context"])
    ctx = "\n\n".join(parts)
    return {"context": ctx[:CAP], "full_chars": len(ctx), "recall_secs": round(secs, 3)}


def main():
    mode = sys.argv[1]
    workers = int(sys.argv[2]) if len(sys.argv) > 2 else 4
    arms = sys.argv[3:] or list(ARMS)
    comps = {name: load(name) for a in arms for name, _ in ARMS[a]}
    if mode == "r7":
        from bakeoff.round7 import read as r7
        S = r7.scenarios()
    else:
        from bakeoff.judge import grade
    qs = [dict(q, gold=q.get("gold") or q.get("truth", "")) for q in common.questions()]  # probes freeze "truth"
    done = set()
    if OUT.exists():
        for line in open(OUT):
            r = json.loads(line)
            if r["label"] != "ERROR":
                done.add((r["arm"], r["qid"]))
    jobs, missing = [], []
    for a in arms:
        for q in qs:
            if (a, q["id"]) in done:
                continue
            c = compose(a, q["id"], comps)
            if c is None:
                missing.append((a, q["id"]))
                continue
            jobs.append((a, q, c))
    if missing:  # no silent skips
        print(f"MISSING components for {len(missing)} (arm, qid): {missing[:10]}", flush=True)
    print(f"{mode}: {len(jobs)} jobs", flush=True)

    def run(j):
        arm, q, c = j
        ctx = c["context"]
        if mode == "r7":
            s = S[q["id"]]
            ans = r7.read(f"r9-{arm}", s["situation"], ctx)
            g = r7.judge(s, ans, tag="r9-r7-judge")
            score = r7.SCORES[s["category"]].get(g.get("label"))
            cat = s["category"]
        else:
            ans = common.reader(f"r9-{arm}", q["question"], ctx or "(no memory available)")
            g = grade(q, ans)
            score, cat = None, q["category"]
        rec = {"harness": mode, "arm": arm, "qid": q["id"], "category": cat, "context_chars": len(ctx),
               "full_chars": c["full_chars"], "recall_secs": c["recall_secs"], "answer": ans,
               "label": g.get("label"), "why": g.get("why", ""), "states_rule": g.get("states_rule"), "score": score,
               "context_shown": ctx if os.environ.get("R9_KEEP_CTX") else None}
        with _lock, open(OUT, "a") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        print(f"{arm} {q['id']} {rec['label']}", flush=True)

    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(run, jobs))


if __name__ == "__main__":
    main()
