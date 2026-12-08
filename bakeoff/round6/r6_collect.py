"""Collect every judged answer from rounds 3, 4, 5 and 5b into one file (hand overrides applied).

Output: $R6/data/all_judged.jsonl with round, system, kind, qid, category, qtype, label, judge_label, answer.
"""
import json
import os
from pathlib import Path

R6 = Path(os.environ.get("R6", "."))
ROUNDS = {
    "r3": Path(os.environ["R3_RESULTS"]),
    "r4": Path(os.environ["R4_RESULTS"]),
    "r5": Path(os.environ["R5_RESULTS"]),
    "r5b": Path(os.environ["R5B_RESULTS"]),
}

# Item 2 tagging: one primary type per question.
QTYPE = {}
for q in "P01 P06 D05 K01 K02 K03 K04 K05 K06 K07 K08 K10 K11".split():
    QTYPE[q] = "exact_identifier"
for q in "P02 P03 P04 P05 P08 P09 P10 D03 D07".split():
    QTYPE[q] = "decision_rule"
for q in "P07 D01 D02 D04 D06 K09 K12 K13".split():
    QTYPE[q] = "people_approval"
for q in "C01 C02 C03 C04 C05 C06 C07".split():
    QTYPE[q] = "changed_fact"
for q in "A01 A02 A03 A04 A05".split():
    QTYPE[q] = "trick"
assert len(QTYPE) == 42


def norm(label: str, cat: str) -> str:  # same as analyze.py
    if cat == "abstain":
        return "correct_abstain" if label in ("correct_abstain", "missed") else "hallucinated"
    return "missed" if label == "correct_abstain" else label


def main():
    out = []
    for rnd, d in ROUNDS.items():
        ov = json.load(open(d / "hand_overrides.json")) if (d / "hand_overrides.json").exists() else {}
        for line in open(d / "judged.jsonl"):
            r = json.loads(line)
            key = f"{r['system']}|{r['qid']}|{r['kind']}"
            judge = r["label"]
            lab = ov.get(key, judge)
            out.append({"round": rnd, "system": r["system"], "kind": r["kind"], "qid": r["qid"],
                        "category": r["category"], "qtype": QTYPE[r["qid"]],
                        "judge_label": norm(judge, r["category"]), "label": norm(lab, r["category"]),
                        "overridden": key in ov, "answer": r["answer"]})
    p = R6 / "data/all_judged.jsonl"
    with open(p, "w") as f:
        for r in out:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    arms = {(r["round"], r["system"], r["kind"]) for r in out}
    print(f"{len(out)} rows, {len(arms)} arms -> {p}")
    json.dump(QTYPE, open(R6 / "data/qtype_tags.json", "w"), indent=1)


if __name__ == "__main__":
    main()
