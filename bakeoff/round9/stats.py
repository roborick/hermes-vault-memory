"""Round 9 statistics: the same methods as rounds 6 to 8, one file per harness.

  python -I -m bakeoff.round9.stats <r6|r7|probes> <answers.jsonl> <gpt.jsonl> <out.json>

Score: r6 and probes = (correct + 0.5 partial) / answerable x 100 (round 6, abstain items reported separately);
r7 = mean label credit (round7.prompts.SCORES) x 100. r6 is also split into the 42 recall questions and the 20 frozen
new questions (ids N*). Bootstrap: resample items, 10,000 reps, seed 6. Paired comparisons resample the same item
ids; r6/probes add exact McNemar on correct vs not correct (round 6). Second judge (GPT): label agreement, Cohen's
kappa and the GPT-graded score. Probe R09 is flagged (stale gold, see FLAGGED) and scored with and without it. Context and latency per arm come from the answer rows (captured per question).
"""
import json
import random
import statistics as st
import sys
from collections import Counter, defaultdict

from bakeoff.round6.r6_stats import mcnemar_exact
from bakeoff.round7.prompts import SCORES
from bakeoff.round7.stats import kappa

B = 10000
CREDIT = {"correct": 1.0, "partial": 0.5}
PAIRS = [("honcho+vault", "brutha-primer+search"), ("honcho+vault", "vault"), ("honcho+vault", "honcho"),
         ("brutha-primer+search", "brutha-search"), ("brutha-primer+search", "vault"),
         ("brutha-primer", "honcho"), ("vault", "brutha-search"),
         ("honcho-ctx8k+vault", "honcho+vault"), ("honcho-ctx8k+vault", "brutha-primer+search"),
         ("honcho-ctx8k+vault", "vault")]
CTRL = "control"


def credit(mode, row, label):
    if mode == "r7":
        return SCORES[row["category"]].get(label, 0.0)
    return CREDIT.get(label, 0.0)


def ci(vals, rng):
    n = len(vals)
    boots = sorted(100 * sum(vals[rng.randrange(n)] for _ in range(n)) / n for _ in range(B))
    return [round(boots[int(0.025 * B)], 1), round(boots[int(0.975 * B) - 1], 1)]


def paired(mode, a, b, qids, rng, field="label"):
    d = [credit(mode, a[q], a[q][field]) - credit(mode, b[q], b[q][field]) for q in qids]
    m = len(d)
    diffs = sorted(100 * sum(d[rng.randrange(m)] for _ in range(m)) / m for _ in range(B))
    lo, hi = diffs[int(0.025 * B)], diffs[int(0.975 * B) - 1]
    res = {"n": m, "diff": round(100 * sum(d) / m, 1), "ci95": [round(lo, 1), round(hi, 1)],
           "p_paired_bootstrap": round(min(1.0, 2 * min(sum(x <= 0 for x in diffs), sum(x >= 0 for x in diffs)) / B), 4),
           "excludes_0": not (lo <= 0 <= hi)}
    if mode != "r7":
        aw = sum(a[q][field] == "correct" and b[q][field] != "correct" for q in qids)
        bw = sum(a[q][field] != "correct" and b[q][field] == "correct" for q in qids)
        res["mcnemar_correct"] = {"a_only": aw, "b_only": bw, "p_exact": round(mcnemar_exact(aw, bw), 4)}
    return res


# Probes flagged after scoring (the frozen file is not edited): R09's gold is the 2026-11-03 admin-merge rule, which the
# corpus later supersedes (episode 64: no admin bypass without a per-merge waiver; episodes 204/249/304: reviewer
# gates retired 2026-12-01). Answers stating the newer rule are graded wrong against the stale gold.
FLAGGED = {"probes": {"R09"}}


def subsets(mode, qids):
    if mode == "probes":
        return {"all": qids, "excl_flagged": [q for q in qids if q not in FLAGGED["probes"]]}
    if mode == "r6":
        return {"all62": qids, "recall42": [q for q in qids if not q.startswith("N")],
                "new20": [q for q in qids if q.startswith("N")]}
    return {"all": qids}


def main():
    mode, src, gsrc, dst = sys.argv[1:5]
    rows = [json.loads(x) for x in open(src)]
    errors = [r for r in rows if r["label"] in (None, "ERROR")]
    g = {}
    try:
        for r in map(json.loads, open(gsrc)):
            if r.get("label") not in (None, "ERROR"):
                g[(r["arm"], r["qid"])] = r
    except FileNotFoundError:
        pass
    arms = defaultdict(dict)
    for r in rows:
        if r["label"] not in (None, "ERROR"):
            arms[r["arm"]][r["qid"]] = r
    rng = random.Random(6)
    out = {"mode": mode, "n_rows": len(rows), "errors": len(errors), "arms": {}, "paired": {}}
    for arm in sorted(arms):
        a = arms[arm]
        allq = sorted(a)
        ans = [q for q in allq if mode == "r7" or a[q]["category"] != "abstain"]
        res = {"n": len(allq), "labels": dict(Counter(a[q]["label"] for q in allq)),
               "context_chars_mean": round(st.mean(a[q]["full_chars"] for q in allq)),
               "context_chars_median": round(st.median(a[q]["full_chars"] for q in allq)),
               "context_chars_shown_mean": round(st.mean(a[q]["context_chars"] for q in allq)),
               "recall_secs_median": round(st.median(a[q]["recall_secs"] for q in allq), 3),
               "recall_secs_mean": round(st.mean(a[q]["recall_secs"] for q in allq), 3), "subsets": {}}
        if mode != "r7":
            ab = [q for q in allq if a[q]["category"] == "abstain"]
            res["abstain_ok"] = f"{sum(a[q]['label'] == 'correct_abstain' for q in ab)}/{len(ab)}"
        for name, qs in subsets(mode, ans).items():
            v = [credit(mode, a[q], a[q]["label"]) for q in qs]
            s = {"n": len(v), "score": round(100 * sum(v) / len(v), 1), "ci95": ci(v, rng)}
            gq = [q for q in qs if (arm, q) in g]
            if gq:
                gv = [credit(mode, a[q], g[(arm, q)]["label"]) for q in gq]
                s["gpt_n"], s["gpt_score"] = len(gq), round(100 * sum(gv) / len(gv), 1)
            res["subsets"][name] = s
        lp = [(a[q]["label"], g[(arm, q)]["label"]) for q in allq if (arm, q) in g]
        if lp:
            res["gpt_agree"] = {"n": len(lp), "agree": round(sum(x == y for x, y in lp) / len(lp), 3), "kappa": kappa(lp)}
        out["arms"][arm] = res
    garms = defaultdict(dict)
    for arm, a in arms.items():
        for q, r in a.items():
            if (arm, q) in g:
                garms[arm][q] = dict(r, label=g[(arm, q)]["label"])
    out["paired_gpt"] = {}
    comps = PAIRS + [(x, CTRL) for x in sorted(arms) if x != CTRL]
    for x, y in comps:
        if x not in arms or y not in arms:
            continue
        common = sorted(q for q in arms[x] if q in arms[y] and (mode == "r7" or arms[x][q]["category"] != "abstain"))
        out["paired"][f"{x} - {y}"] = {name: paired(mode, arms[x], arms[y], qs, rng)
                                       for name, qs in subsets(mode, common).items()}
        gcommon = [q for q in common if q in garms[x] and q in garms[y]]
        if gcommon:
            out["paired_gpt"][f"{x} - {y}"] = {name: paired(mode, garms[x], garms[y], qs, rng)
                                               for name, qs in subsets(mode, gcommon).items()}
    allp = [(r["label"], g[(r["arm"], r["qid"])]["label"]) for r in rows if (r["arm"], r["qid"]) in g]
    out["gpt_overall"] = {"n": len(allp), "agree": round(sum(x == y for x, y in allp) / max(1, len(allp)), 3),
                          "kappa": kappa(allp)}
    json.dump(out, open(dst, "w"), indent=1)
    print(f"{mode}: {len(out['arms'])} arms, {len(rows)} rows, {len(errors)} errors -> {dst}")


if __name__ == "__main__":
    main()
