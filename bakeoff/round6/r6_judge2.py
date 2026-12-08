"""Item 4: second judge (gpt-6.1-sol via openai-codex ChatGPT plan) vs the Haiku judge.

Usage: python3 -I r6_judge2.py <all_judged.jsonl> <jobs.jsonl> <gpt_out.jsonl> <out.json> [--sample out_sample.jsonl]
Agreement is computed on the raw Haiku judge label (judge_label, before the hand overrides) and also vs the final
(overridden) label. Labels are compared exact (7 labels) and collapsed to points (1 / 0.5 / 0 for answerable,
correct_abstain vs not for abstain). Rankings: per (round, system) score under each judge, Spearman rho + Kendall tau.
"""
import hashlib, json, random, sys, collections, itertools

ALL, JOBS, GPT, OUT = sys.argv[1:5]
SAMPLE = sys.argv[sys.argv.index("--sample") + 1] if "--sample" in sys.argv else None


def key(qid, ans):
    return hashlib.sha1((qid + "\x00" + ans.strip()).encode()).hexdigest()[:16]


gpt = {}
for l in open(GPT):
    r = json.loads(l)
    gpt[r["key"]] = r
jobs = {json.loads(l)["key"]: json.loads(l) for l in open(JOBS)}
rows = [json.loads(l) for l in open(ALL)]
ABSTAIN = {r["qid"] for r in rows if r.get("category") == "abstain"}

PTS = {"correct": 1.0, "partial": 0.5}


def pts(label, qid):
    if qid in ABSTAIN:
        return 1.0 if label == "correct_abstain" else 0.0
    return PTS.get(label, 0.0)


def kappa(pairs):
    n = len(pairs)
    cats = sorted({a for a, _ in pairs} | {b for _, b in pairs})
    po = sum(a == b for a, b in pairs) / n
    ca = collections.Counter(a for a, _ in pairs)
    cb = collections.Counter(b for _, b in pairs)
    pe = sum(ca[c] * cb[c] for c in cats) / n / n
    return (po - pe) / (1 - pe) if pe < 1 else 1.0


def weighted_kappa(pairs, levels=(0.0, 0.5, 1.0)):
    # linear-weighted kappa on the 3-level point scale
    n = len(pairs)
    w = lambda a, b: 1 - abs(a - b) / (levels[-1] - levels[0])
    po = sum(w(a, b) for a, b in pairs) / n
    ca = collections.Counter(a for a, _ in pairs)
    cb = collections.Counter(b for _, b in pairs)
    pe = sum(ca[x] * cb[y] * w(x, y) for x in levels for y in levels) / n / n
    return (po - pe) / (1 - pe)


missing = 0
joined = []
for r in rows:
    k = key(r["qid"], r["answer"])
    g = gpt.get(k)
    if not g or g.get("label") in (None, "error"):
        missing += 1
        continue
    joined.append(dict(r, gpt_label=g["label"], gpt_why=g.get("why", "")))

res = {"judge2_model": "gpt-6.1-sol (openai-codex ChatGPT plan)", "rows": len(rows), "joined": len(joined),
       "unique_answers_graded": len(gpt), "missing": missing}
for ref in ("judge_label", "label"):
    pairs = [(r[ref], r["gpt_label"]) for r in joined]
    ppairs = [(pts(r[ref], r["qid"]), pts(r["gpt_label"], r["qid"])) for r in joined]
    res[f"vs_{ref}"] = {
        "exact_agreement": round(sum(a == b for a, b in pairs) / len(pairs), 4),
        "cohen_kappa_7label": round(kappa(pairs), 4),
        "points_agreement": round(sum(a == b for a, b in ppairs) / len(ppairs), 4),
        "cohen_kappa_points": round(kappa(ppairs), 4),
        "linear_weighted_kappa_points": round(weighted_kappa(ppairs), 4),
        "confusion": {f"{a}->{b}": c for (a, b), c in sorted(collections.Counter(pairs).items(), key=lambda x: -x[1])},
    }
    # unique-answer view (dedupe by key) so repeated identical answers don't inflate agreement
    seen = {}
    for r in joined:
        seen.setdefault(key(r["qid"], r["answer"]), r)
    up = [(r[ref], r["gpt_label"]) for r in seen.values()]
    res[f"vs_{ref}"]["unique_answers"] = len(up)
    res[f"vs_{ref}"]["unique_exact_agreement"] = round(sum(a == b for a, b in up) / len(up), 4)
    res[f"vs_{ref}"]["unique_cohen_kappa_7label"] = round(kappa(up), 4)

# per-system scores under each judge
by = collections.defaultdict(list)
for r in joined:
    by[(r["round"], r["system"])].append(r)
scores = []
for (rnd, sysname), rs in sorted(by.items()):
    ans = [r for r in rs if r["qid"] not in ABSTAIN]
    if not ans:
        continue
    n = len(ans)
    s_h = sum(pts(r["label"], r["qid"]) for r in ans) / n * 100
    s_hr = sum(pts(r["judge_label"], r["qid"]) for r in ans) / n * 100
    s_g = sum(pts(r["gpt_label"], r["qid"]) for r in ans) / n * 100
    scores.append({"round": rnd, "system": sysname, "n": n, "haiku_final": round(s_h, 1), "haiku_raw": round(s_hr, 1),
                   "gpt": round(s_g, 1), "delta_gpt_minus_final": round(s_g - s_h, 1)})


def ranks(vals):
    order = sorted(range(len(vals)), key=lambda i: -vals[i])
    rk = [0.0] * len(vals)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and vals[order[j + 1]] == vals[order[i]]:
            j += 1
        for t in range(i, j + 1):
            rk[order[t]] = (i + j) / 2 + 1
        i = j + 1
    return rk


def spearman(a, b):
    ra, rb = ranks(a), ranks(b)
    n = len(a)
    ma, mb = sum(ra) / n, sum(rb) / n
    cov = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    va = sum((x - ma) ** 2 for x in ra) ** 0.5
    vb = sum((y - mb) ** 2 for y in rb) ** 0.5
    return cov / va / vb if va and vb else float('nan')


def kendall(a, b):
    c = d = 0
    for i, j in itertools.combinations(range(len(a)), 2):
        s = (a[i] - a[j]) * (b[i] - b[j])
        c += s > 0
        d += s < 0
    return (c - d) / (c + d) if c + d else 1.0


res["per_system"] = scores
res["ranking"] = {}
for rnd in sorted({s["round"] for s in scores}) + ["all"]:
    ss = [s for s in scores if rnd == "all" or s["round"] == rnd]
    if len(ss) < 3:
        continue
    h = [s["haiku_final"] for s in ss]
    g = [s["gpt"] for s in ss]
    top_h = max(ss, key=lambda s: s["haiku_final"])
    top_g = max(ss, key=lambda s: s["gpt"])
    res["ranking"][rnd] = {"systems": len(ss), "spearman": round(spearman(h, g), 3), "kendall_tau": round(kendall(h, g), 3),
                           "top_haiku": f'{top_h["system"]} {top_h["haiku_final"]}',
                           "top_gpt": f'{top_g["system"]} {top_g["gpt"]}',
                           "rank_changes": sum(1 for x, y in zip(ranks(h), ranks(g)) if abs(x - y) >= 2)}
json.dump(res, open(OUT, "w"), indent=1)
print(json.dumps({k: v for k, v in res.items() if k != "per_system"}, indent=1)[:4000])

if SAMPLE:
    rng = random.Random(6)
    uniq = {}
    for r in joined:
        uniq.setdefault(key(r["qid"], r["answer"]), r)
    pool = sorted(uniq.values(), key=lambda r: key(r["qid"], r["answer"]))
    # stratify: half where the judges disagree, half random agreeing
    dis = [r for r in pool if pts(r["label"], r["qid"]) != pts(r["gpt_label"], r["qid"])]
    agr = [r for r in pool if r not in dis]
    pick = rng.sample(dis, min(15, len(dis))) + rng.sample(agr, 30 - min(15, len(dis)))
    rng.shuffle(pick)
    with open(SAMPLE, "w") as f:
        for i, r in enumerate(pick, 1):
            j = jobs.get(key(r["qid"], r["answer"]), {})
            f.write(json.dumps({"n": i, "round": r["round"], "system": r["system"], "qid": r["qid"],
                                "question": j.get("question"), "gold": j.get("gold"), "answer": r["answer"],
                                "haiku_label": r["judge_label"], "final_label": r["label"], "gpt_label": r["gpt_label"],
                                "gpt_why": r["gpt_why"], "rick_label": ""}) + "\n")
    print("sample", len(pick), "disagree", min(15, len(dis)), "->", SAMPLE)
