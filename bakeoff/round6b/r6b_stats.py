"""Round 6b stats, round 6's method (r6_stats.py): score = (correct + 0.5 partial) / answerable x100; bootstrap over
questions (10,000 reps, seed 6); paired bootstrap + exact McNemar vs the control arm at the same budget (A@8k / A@33k;
navigation arms vs A@33k, the same 33k character budget). Changed-fact (7 q) and the other question types reported
separately. Cost: reader tokens per question (proxy usage log: input incl. cache + output), latency, build, disk.

  python3 -I r6b_stats.py   -> results/r6b_stats.json, results/r6b_report_tables.md
"""
import json
import os
import random
import subprocess
from collections import defaultdict
from math import comb
from pathlib import Path

B6 = Path(os.environ.get("B6", "."))
CREDIT = {"correct": 1.0, "partial": 0.5}
QTYPES = ["exact_identifier", "decision_rule", "people_approval", "changed_fact", "paraphrase", "now"]
NB = 10000
ORDER = ["A", "B", "C", "Clog", "D", "F-B", "F-D", "E-D", "E-B"]


def credit(l):
    return CREDIT.get(l, 0.0)


def mcnemar(b, c):
    n = b + c
    return 1.0 if n == 0 else min(1.0, 2 * sum(comb(n, i) for i in range(min(b, c) + 1)) / 2 ** n)


def main():
    tags = json.load(open(B6 / "corpus" / "qtype_tags.json"))
    qs = {q["id"]: q for q in json.load(open(B6 / "corpus" / "questions_frozen.json"))["questions"]}
    rows = {}
    for l in open(B6 / "results" / "r6_answers.jsonl"):
        r = json.loads(l)
        if r["label"] != "ERROR":
            rows[(r["arm"], r["qid"])] = r  # last wins
    arms = defaultdict(dict)
    for (arm, qid), r in rows.items():
        qt = tags.get(qid) or qs[qid]["category"]
        r["qtype"] = "trick" if qt == "trick" else qt
        arms[arm][qid] = r
    # usage from proxy log
    use = defaultdict(lambda: {"calls": 0, "tok": 0, "out": 0, "secs": 0.0})
    for l in open(B6 / "proxy" / "logs" / "proxy-usage.jsonl"):
        u = json.loads(l)
        k = u["tag"].removeprefix("r6b-")
        x = use[k]
        x["calls"] += 1
        x["tok"] += u.get("inp", 0) + u.get("cache_read", 0) + u.get("cache_write", 0) + u.get("out", 0)
        x["out"] += u.get("out", 0)
        x["secs"] += u.get("secs", 0)
    nav = defaultdict(list)
    navf = B6 / "results" / "nav_trace.jsonl"
    order_nav = []
    if navf.exists():
        for l in open(navf):
            order_nav.append(json.loads(l))
    for t in order_nav:  # rows without "arm" were written by the first (E-D) run
        nav[t.get("arm", "E-D@nav")].append(t)
    rng = random.Random(6)
    out = {}

    def sort_key(a):
        s, _, b = a.partition("@")
        return (ORDER.index(s) if s in ORDER else 99, b)

    for arm in sorted(arms, key=sort_key):
        a = arms[arm]
        qids = sorted(q for q in a if a[q]["category"] != "abstain")
        n = len(qids)
        cr = [credit(a[q]["label"]) for q in qids]
        boots = sorted(100 * sum(cr[rng.randrange(n)] for _ in range(n)) / n for _ in range(NB))
        res = {"n_answerable": n, "n_total": len(a), "score": round(100 * sum(cr) / n, 1),
               "ci95": [round(boots[int(.025 * NB)], 1), round(boots[int(.975 * NB) - 1], 1)],
               "correct": sum(a[q]["label"] == "correct" for q in qids),
               "score_orig42": round(100 * sum(credit(a[q]["label"]) for q in qids if not q.startswith("N")) /
                                     max(1, sum(not q.startswith("N") for q in qids)), 1),
               "score_new20": round(100 * sum(credit(a[q]["label"]) for q in qids if q.startswith("N")) /
                                    max(1, sum(q.startswith("N") for q in qids)), 1),
               "abstain_ok": f"{sum(a[q]['label'] == 'correct_abstain' for q in a if a[q]['category'] == 'abstain')}/"
                             f"{sum(a[q]['category'] == 'abstain' for q in a)}", "by_qtype": {}}
        for t in QTYPES:
            s = [q for q in qids if a[q]["qtype"] == t]
            if s:
                res["by_qtype"][t] = {"n": len(s), "score": round(100 * sum(credit(a[q]["label"]) for q in s) / len(s), 1),
                                      "labels": {q: a[q]["label"] for q in s} if t == "changed_fact" else None}
        base_arm = "A@8k" if arm.endswith("@8k") else "A@33k"
        base = arms.get(base_arm)
        if base and arm != base_arm:
            common = [q for q in qids if q in base]
            d = [credit(a[q]["label"]) - credit(base[q]["label"]) for q in common]
            m = len(d)
            diffs = sorted(100 * sum(d[rng.randrange(m)] for _ in range(m)) / m for _ in range(NB))
            lo, hi = diffs[int(.025 * NB)], diffs[int(.975 * NB) - 1]
            bw = sum(a[q]["label"] == "correct" and base[q]["label"] != "correct" for q in common)
            vw = sum(a[q]["label"] != "correct" and base[q]["label"] == "correct" for q in common)
            res["vs_control"] = {"control": base_arm, "diff": round(100 * sum(d) / m, 1), "ci95": [round(lo, 1), round(hi, 1)],
                                 "p_paired_bootstrap": round(min(1.0, 2 * min(sum(x <= 0 for x in diffs), sum(x >= 0 for x in diffs)) / NB), 4),
                                 "mcnemar": {"arm_only": bw, "control_only": vw, "p_exact": round(mcnemar(bw, vw), 4)},
                                 "significant_at_0.05": not (lo <= 0 <= hi)}
        # cost
        if arm in nav:
            t = nav[arm]
            k = len(t)
            res["reader"] = {"calls_per_q": round(sum(x["calls"] for x in t) / k, 2),
                             "tokens_per_q": round(sum(x["tok_in"] + x["tok_out"] for x in t) / k),
                             "opens_per_q": round(sum(x["opens"] for x in t) / k, 2),
                             "chars_read_per_q": round(sum(x["chars_read"] for x in t) / k),
                             "latency_s_per_q": round(sum(x["secs"] for x in t) / k, 1)}
        else:
            u = use.get(f"{arm}-reader")
            if u:
                res["reader"] = {"calls_per_q": round(u["calls"] / len(a), 2), "tokens_per_q": round(u["tok"] / u["calls"]),
                                 "latency_s_per_q": round(u["secs"] / u["calls"], 1)}
        out[arm] = res
    # recall latency (retrieval only) per system
    rec = {}
    for p in sorted((B6 / "data" / "ctx").glob("*@pad.jsonl")):
        r = [json.loads(l) for l in open(p)]
        rec[p.stem.split("@")[0]] = {"recall_ms_mean": round(1000 * sum(x["recall_secs"] for x in r) / len(r), 1),
                                     "pad_chars_mean": round(sum(x["context_chars"] for x in r) / len(r))}
    build = defaultdict(lambda: {"calls": 0, "inp": 0, "out": 0, "secs": 0.0})
    bc = B6 / "data" / "C" / "work" / "build_calls.jsonl"
    for l in open(bc):
        b = json.loads(l)
        x = build[b["stage"]]
        x["calls"] += 1
        x["inp"] += b["inp"]
        x["out"] += b["out"]
        x["secs"] += b["secs"]
    for k in ("extract", "canon", "synth"):
        u = use.get(f"distill-{k}")
        if u:
            build[k]["proxy_tokens_incl_cache"] = u["tok"]
    disk = {}
    for name in ("A/vault", "B/bundle", "C/bundle", "D/bundle", "Clog/bundle"):
        p = B6 / "data" / name
        files = [f for f in p.rglob("*.md")]
        disk[name] = {"md_files": len(files), "bytes": sum(f.stat().st_size for f in files),
                      "du_kb": int(subprocess.run(["du", "-sk", str(p)], capture_output=True, text=True).stdout.split()[0])}
    for name in ("A", "B", "C", "D", "Clog"):
        disk[name + "/index.sqlite"] = {"bytes": (B6 / "data" / name / "index.sqlite").stat().st_size}
    totals = {"proxy_calls": sum(x["calls"] for x in use.values()), "proxy_tokens": sum(x["tok"] for x in use.values())}
    json.dump({"arms": out, "recall": rec, "build": build, "disk": disk, "usage_by_tag": use, "totals": totals},
              open(B6 / "results" / "r6b_stats.json", "w"), indent=1)
    # markdown
    L = ["| arm | score (55) | 95% CI | orig 42 (37) | new 20 (18) | vs A, same budget [95% CI] | McNemar arm/A | changed-fact (7) | abstain ok | reader tok/q | latency s/q |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]
    for arm, r in out.items():
        v = r.get("vs_control")
        vs = f"{v['diff']:+.1f} [{v['ci95'][0]:+.1f}, {v['ci95'][1]:+.1f}]{' *' if v['significant_at_0.05'] else ''}" if v else "-"
        mc = f"{v['mcnemar']['arm_only']}/{v['mcnemar']['control_only']} p={v['mcnemar']['p_exact']}" if v else "-"
        cf = r["by_qtype"].get("changed_fact", {}).get("score", "-")
        rd = r.get("reader", {})
        L.append(f"| {arm} | {r['score']} | {r['ci95'][0]}-{r['ci95'][1]} | {r['score_orig42']} | {r['score_new20']} | {vs} | {mc} | {cf} | {r['abstain_ok']} | "
                 f"{rd.get('tokens_per_q', '-')} | {rd.get('latency_s_per_q', '-')} |")
    L += ["", "| arm | " + " | ".join(QTYPES) + " |", "|---|" + "---|" * len(QTYPES)]
    for arm, r in out.items():
        L.append(f"| {arm} | " + " | ".join(str(r["by_qtype"].get(t, {}).get("score", "-")) for t in QTYPES) + " |")
    L += ["", "Changed-fact questions (label per arm):", "", "| arm | " + " | ".join(
        sorted(next(iter(out.values()))["by_qtype"]["changed_fact"]["labels"])) + " |", "|---|" + "---|" * 7]
    for arm, r in out.items():
        lab = r["by_qtype"].get("changed_fact", {}).get("labels") or {}
        L.append(f"| {arm} | " + " | ".join(lab.get(q, "-") for q in sorted(lab)) + " |")
    (B6 / "results" / "r6b_report_tables.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))
    print(json.dumps({"recall": rec, "build": build, "disk": disk, "totals": totals}, indent=1))


if __name__ == "__main__":
    main()
