"""Items 2 and 5: per-question-type breakdown and bootstrap CIs / paired tests vs the same-round vault.

Usage: python3 -I r6_stats.py <all_judged.jsonl> <out.json> [label_field]
Score = (correct + 0.5 partial) / answerable, x100. Bootstrap resamples questions (10,000 reps, seed 6).
Paired test vs vault: paired bootstrap over the same question ids (two-sided p from the share of
resampled differences crossing 0) and exact McNemar on 'correct' vs 'not correct'.
"""
import json
import random
import sys
from collections import defaultdict
from math import comb

CREDIT = {"correct": 1.0, "partial": 0.5}
QTYPES = ["exact_identifier", "decision_rule", "people_approval", "changed_fact", "paraphrase", "now"]
B = 10000


def credit(label):
    return CREDIT.get(label, 0.0)


def mcnemar_exact(b, c):
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    p = sum(comb(n, i) for i in range(0, k + 1)) / 2 ** n
    return min(1.0, 2 * p)


def main():
    src, dst = sys.argv[1], sys.argv[2]
    field = sys.argv[3] if len(sys.argv) > 3 else "label"
    rows = [json.loads(l) for l in open(src)]
    arms = defaultdict(dict)
    for r in rows:
        arms[(r["round"], r["system"], r["kind"])][r["qid"]] = r
    rng = random.Random(6)
    out = {}
    for key in sorted(arms):
        a = arms[key]
        qids = sorted(q for q, r in a.items() if r["category"] != "abstain")
        cr = [credit(a[q][field]) for q in qids]
        n = len(qids)
        score = 100 * sum(cr) / n
        boots = sorted(100 * sum(cr[rng.randrange(n)] for _ in range(n)) / n for _ in range(B))
        res = {"round": key[0], "system": key[1], "kind": key[2], "n": n, "score": round(score, 1),
               "ci95": [round(boots[int(0.025 * B)], 1), round(boots[int(0.975 * B) - 1], 1)],
               "abstain_ok": sum(a[q][field] == "correct_abstain" for q in a if a[q]["category"] == "abstain"),
               "by_qtype": {}}
        for t in QTYPES:
            qs = [q for q in qids if a[q]["qtype"] == t]
            if qs:
                res["by_qtype"][t] = round(100 * sum(credit(a[q][field]) for q in qs) / len(qs), 1)
        n_abs = sum(a[q]["category"] == "abstain" for q in a)
        res["by_qtype"]["trick_abstain_ok"] = f"{res['abstain_ok']}/{n_abs}"
        vault = arms.get((key[0], "vault", "reader"))
        if vault and key[1] != "vault":
            common = [q for q in qids if q in vault]
            d = [credit(a[q][field]) - credit(vault[q][field]) for q in common]
            m = len(d)
            diffs = sorted(100 * sum(d[rng.randrange(m)] for _ in range(m)) / m for _ in range(B))
            lo, hi = diffs[int(0.025 * B)], diffs[int(0.975 * B) - 1]
            p_boot = min(1.0, 2 * min(sum(x <= 0 for x in diffs), sum(x >= 0 for x in diffs)) / B)
            bwin = sum(a[q][field] == "correct" and vault[q][field] != "correct" for q in common)
            vwin = sum(a[q][field] != "correct" and vault[q][field] == "correct" for q in common)
            res["vs_vault"] = {"diff": round(100 * sum(d) / m, 1), "ci95": [round(lo, 1), round(hi, 1)],
                               "p_paired_bootstrap": round(p_boot, 4),
                               "mcnemar_correct": {"system_only": bwin, "vault_only": vwin,
                                                   "p_exact": round(mcnemar_exact(bwin, vwin), 4)},
                               "significant_at_0.05": not (lo <= 0 <= hi)}
        out["|".join(key)] = res
    json.dump(out, open(dst, "w"), indent=1)
    print(f"{len(out)} arms -> {dst}")


if __name__ == "__main__":
    main()
