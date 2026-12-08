"""Items 1 and 3: turn results/r6_answers.jsonl into r6_stats rows.
  42 original questions: round r6-8k / r6-33k (equal-budget arms), system = base system name.
  20 new questions:      round r6new-native / r6new-8k / r6new-33k / r6new-own.
Usage: python3 -I r6_item1.py <r6_answers.jsonl> <qtype_tags.json> <out_rows.jsonl> [extra_answers.jsonl ...]"""
import glob
import json
import os
import sys

src, tags, dst = sys.argv[1:4]
qt = json.load(open(tags))
f = open(dst, "w")
if True:
    for p in [src] + sys.argv[4:]:
        for l in open(p):
            r = json.loads(l)
            if r["arm"] == "hindsight-own@native":  # own-answer system: no retrieved context, only @own is meaningful
                continue
            if r.get("label") in (None, "ERROR"):
                continue
            base, arm = r["arm"].split("@")
            new = r["qid"].startswith("N")
            rnd = ("r6new-" if new else "r6-") + arm
            qtype = r["category"] if new else qt.get(r["qid"], "trick")
            f.write(json.dumps({"round": rnd, "system": base, "kind": "reader", "qid": r["qid"], "category": r["category"],
                                "qtype": qtype, "label": r["label"], "judge_label": r["label"], "answer": r.get("answer") or "",
                                "context_chars": r.get("context_chars")}) + "\n")

    # item 8 digest arm rows (7 changed-fact questions x 3 reps x 4 arms), round = r6dig-<arm>, system = vault-repN
    R6 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for jf in sorted(glob.glob(f"{R6}/digest/*/results/judged.jsonl")):
        arm = jf.split("/digest/")[1].split("/")[0]
        ans = {}
        for af in glob.glob(os.path.dirname(jf) + "/vault-rep*_answers.jsonl"):
            sysname = os.path.basename(af).replace("_answers.jsonl", "")
            for l in open(af):
                a = json.loads(l)
                ans[(sysname, a["qid"])] = a.get("answer") or ""
        for l in open(jf):
            r = json.loads(l)
            f.write(json.dumps({"round": f"r6dig-{arm}", "system": r["system"], "kind": "reader", "qid": r["qid"],
                                "category": "changed", "qtype": "changed_fact", "label": r["label"],
                                "judge_label": r["label"], "answer": ans.get((r["system"], r["qid"]), "")}) + "\n")
