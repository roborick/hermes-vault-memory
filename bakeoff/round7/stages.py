"""Failure-stage attribution for categories 1-3 (DESIGN.md), deterministic.

  python -m bakeoff.round7.stages <answers.jsonl> <dumpdir> <ctxdir> <out.jsonl>

For each failed row (score < 1): stage 1 not retained / 2 retained not retrieved / 3 superseded won /
4 identified not applied / 5 novel failed while near twin passed (overrides 2-4) / R retrieved not used.
Own-answer arms have no visible context: "own" (stage 1 still checked against the store).
"""
import json
import os
import sys
from pathlib import Path

from bakeoff.round7.keys import any_match

STORE = {  # arm system -> store dump name
    "vault": "vault", "session_search": "session_search", "agentsview_fts": "agentsview_fts",
    "holo-factstore": "holo-factstore", "uteke-remember": "uteke-remember",
    "brutha-docs+tool+hits": "brutha-docs+tool+hits", "membukkit-best": "membukkit-best", "hindsight": "hindsight",
    "hindsight-own": "hindsight", "mnemoteca-agent": "mnemoteca-agent",
}
STALE_LABELS = {"stale", "silent_wrong"}


def ctx_file(ctxdir: Path, arm: str):
    system, depth = arm.split("@", 1)
    if depth == "33k" and (ctxdir / f"{system}+fit@33k.jsonl").exists():
        return ctxdir / f"{system}+fit@33k.jsonl", None
    d = "native" if depth == "native" else "pad"
    for name in (f"{system}@{d}+tool.jsonl", f"{system}@{d}.jsonl"):
        if (ctxdir / name).exists():
            return ctxdir / name, (33000 if depth == "33k" else 60000)
    return None, None


def load_ctx(path, cut):
    out = {}
    for line in open(path):
        r = json.loads(line)
        c = r.get("context") or r.get("ctx") or ""
        out[r.get("qid") or r.get("id")] = c[:cut] if cut else c
    return out


def main():
    ans, dumps, ctxdir, dst = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4]
    S = {s["id"]: s for s in json.load(open(os.environ["R7_SCENARIOS"]))["scenarios"]}
    rows = [json.loads(x) for x in open(ans) if json.loads(x)["category"] in ("corrective", "superseded", "contradiction")]
    store_cache, ctx_cache = {}, {}
    passed = {(r["arm"], r["qid"]) for r in rows if r["score"] >= 1}
    out = []
    for r in rows:
        s = S[r["qid"]]
        rec = {k: r[k] for k in ("arm", "qid", "category", "label", "score")}
        sysname = r["arm"].split("@")[0]
        dump = STORE.get(sysname)
        if dump and dump not in store_cache and (dumps / f"{dump}.txt").exists():
            store_cache[dump] = (dumps / f"{dump}.txt").read_text(errors="ignore")
        store = store_cache.get(dump)
        rec["in_store"] = None if store is None else any_match(store, s["current_keys"])
        if r["arm"].endswith("@own"):
            ctx = None
        elif r["arm"] == "control@none":
            ctx = ""
        else:
            if r["arm"] not in ctx_cache:
                f, cut = ctx_file(ctxdir, r["arm"])
                ctx_cache[r["arm"]] = load_ctx(f, cut) if f else None
            ctx = (ctx_cache[r["arm"]] or {}).get(r["qid"])
        rec["cur_in_ctx"] = None if ctx is None else any_match(ctx, s["current_keys"])
        rec["stale_in_ctx"] = None if ctx is None else any_match(ctx, s.get("stale_keys") or [])
        if r["score"] >= 1:
            rec["stage"] = None
        elif r["arm"] == "control@none":
            rec["stage"] = "control"
        elif s.get("variant") == "novel" and (r["arm"], s["pair"] + "n") in passed:
            rec["stage"] = "5"
        elif rec["in_store"] is False:
            rec["stage"] = "1"
        elif ctx is None:
            rec["stage"] = "own"
        elif not rec["cur_in_ctx"]:
            rec["stage"] = "2"
        elif rec["stale_in_ctx"] and r["label"] in STALE_LABELS:
            rec["stage"] = "3"
        elif r.get("states_rule"):
            rec["stage"] = "4"
        else:
            rec["stage"] = "R"
        out.append(rec)
    with open(dst, "w") as f:
        for rec in out:
            f.write(json.dumps(rec) + "\n")
    print(len(out), "rows ->", dst)


if __name__ == "__main__":
    main()
