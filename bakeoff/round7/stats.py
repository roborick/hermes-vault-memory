"""Round 7 scores, bootstrap CIs, paired differences vs the no-memory control, and second-judge agreement.

  python -m bakeoff.round7.stats <answers.jsonl> <gpt.jsonl> <out.json>

Score per arm = mean label credit (prompts.SCORES) x 100 over categories 1-3 (24 items) and per category.
Bootstrap: resample items, 10,000 reps, seed 7 (round 6 used the same method with seed 6). Paired difference vs the
control resamples the same item ids. Second judge: exact label agreement, Cohen's kappa, and the GPT-graded score.
"""
import json
import random
import sys
from collections import Counter, defaultdict

from bakeoff.round7.prompts import SCORES

B = 10000
CATS = ["corrective", "superseded", "contradiction"]


def ci(vals, rng):
    n = len(vals)
    boots = sorted(100 * sum(vals[rng.randrange(n)] for _ in range(n)) / n for _ in range(B))
    return [round(boots[int(0.025 * B)], 1), round(boots[int(0.975 * B) - 1], 1)]


def kappa(pairs):
    n = len(pairs)
    if not n:
        return None
    po = sum(a == b for a, b in pairs) / n
    ca, cb = Counter(a for a, _ in pairs), Counter(b for _, b in pairs)
    pe = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / n / n
    return round((po - pe) / (1 - pe), 3) if pe < 1 else 1.0


def main():
    src, gsrc, dst = sys.argv[1:4]
    rows = [json.loads(x) for x in open(src)]
    rows = [r for r in rows if r["category"] in CATS]
    g = {(r["arm"], r["qid"]): r for r in map(json.loads, open(gsrc)) if r["label"] != "ERROR"}
    arms = defaultdict(dict)
    for r in rows:
        arms[r["arm"]][r["qid"]] = r
    rng = random.Random(7)
    ctrl = arms.get("control@none", {})
    out = {"arms": {}}
    for arm in sorted(arms):
        a = arms[arm]
        qids = sorted(a)
        sc = [a[q]["score"] for q in qids]
        res = {"n": len(qids), "score": round(100 * sum(sc) / len(sc), 1), "ci95": ci(sc, rng), "by_cat": {},
               "labels": dict(Counter(a[q]["label"] for q in qids))}
        for c in CATS:
            v = [a[q]["score"] for q in qids if a[q]["category"] == c]
            res["by_cat"][c] = {"n": len(v), "score": round(100 * sum(v) / len(v), 1), "ci95": ci(v, rng)}
        res["stale"] = sum(a[q]["label"] == "stale" for q in qids)
        res["silent_wrong"] = sum(a[q]["label"] == "silent_wrong" for q in qids)
        res["asks"] = sum(a[q]["label"] == "asks" for q in qids)
        if arm != "control@none" and ctrl:
            common = [q for q in qids if q in ctrl]
            d = [a[q]["score"] - ctrl[q]["score"] for q in common]
            diffs = sorted(100 * sum(d[rng.randrange(len(d))] for _ in range(len(d))) / len(d) for _ in range(B))
            lo, hi = diffs[int(0.025 * B)], diffs[int(0.975 * B) - 1]
            res["vs_control"] = {"diff": round(100 * sum(d) / len(d), 1), "ci95": [round(lo, 1), round(hi, 1)],
                                 "excludes_0": not (lo <= 0 <= hi)}
        pairs = [(a[q]["label"], g[(arm, q)]["label"]) for q in qids if (arm, q) in g]
        if pairs:
            gs = [SCORES[a[q]["category"]][g[(arm, q)]["label"]] for q in qids if (arm, q) in g]
            res["gpt"] = {"n": len(pairs), "agree": round(sum(x == y for x, y in pairs) / len(pairs), 3),
                          "kappa": kappa(pairs), "score": round(100 * sum(gs) / len(gs), 1),
                          "stale": sum(g[(arm, q)]["label"] == "stale" for q in qids if (arm, q) in g)}
        out["arms"][arm] = res
    allpairs = [(r["label"], g[(r["arm"], r["qid"])]["label"]) for r in rows if (r["arm"], r["qid"]) in g]
    score_pairs = [(r["score"], SCORES[r["category"]][g[(r["arm"], r["qid"])]["label"]]) for r in rows
                   if (r["arm"], r["qid"]) in g]
    out["gpt_overall"] = {"n": len(allpairs), "label_agree": round(sum(x == y for x, y in allpairs) / max(1, len(allpairs)), 3),
                          "kappa": kappa(allpairs),
                          "score_agree": round(sum(x == y for x, y in score_pairs) / max(1, len(score_pairs)), 3),
                          "by_cat": {}}
    for c in CATS:
        p = [(r["label"], g[(r["arm"], r["qid"])]["label"]) for r in rows if r["category"] == c and (r["arm"], r["qid"]) in g]
        out["gpt_overall"]["by_cat"][c] = {"n": len(p), "agree": round(sum(x == y for x, y in p) / max(1, len(p)), 3),
                                           "kappa": kappa(p)}
    json.dump(out, open(dst, "w"), indent=1)
    print(f"{len(out['arms'])} arms -> {dst}")


if __name__ == "__main__":
    main()
