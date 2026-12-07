"""Aggregate graded answers into $BAKEOFF_DIR/results/scorecard.json and print a table.

  python -m bakeoff.analyze

Score = correct + 0.5 x partial over the answerable questions; abstain = refusals on the trick questions.
Hand overrides (results/hand_overrides.json, {"<system>|<qid>|<kind>": "<label>"}) are applied and
reported, so every manual change to a grade is visible.
"""
from __future__ import annotations

import collections
import json
import statistics

from . import common

CATS = ("policy", "decision", "kanban", "changed", "abstain")


def norm(cat: str, label: str) -> str:
    if cat == "abstain":
        return "correct_abstain" if label in ("correct_abstain", "missed") else "hallucinated"
    return "missed" if label == "correct_abstain" else label


def score_rows(rows: list[dict]) -> dict:
    c = collections.Counter(r["label"] for r in rows)
    ans = [r for r in rows if r["category"] != "abstain"]
    ab = [r for r in rows if r["category"] == "abstain"]
    pts = sum(1 if r["label"] == "correct" else 0.5 if r["label"] == "partial" else 0 for r in ans)
    return {"n": len(rows), "labels": dict(c), "answerable_n": len(ans),
            "accuracy_pct": round(100 * pts / max(1, len(ans)), 1),
            "strict_correct_pct": round(100 * sum(r["label"] == "correct" for r in ans) / max(1, len(ans)), 1),
            "abstain_ok": f"{sum(r['label'] == 'correct_abstain' for r in ab)}/{len(ab)}",
            "hallucinated": c.get("hallucinated", 0), "wrong": c.get("wrong", 0), "stale": c.get("stale", 0),
            "missed": c.get("missed", 0)}


def main() -> dict:
    R = common.RESULTS
    J = [json.loads(line) for line in open(R / "judged.jsonl")]
    for j in J:
        j["label"] = norm(j["category"], j["label"])
    overrides = json.load(open(R / "hand_overrides.json")) if (R / "hand_overrides.json").exists() else {}
    for j in J:
        k = f"{j['system']}|{j['qid']}|{j['kind']}"
        if k in overrides:
            j["judge_label"], j["label"] = j["label"], overrides[k]
    out: dict = {"hand_overrides": overrides, "systems": {}}
    for s in sorted({j["system"] for j in J}):
        e: dict = {}
        for kind in ("reader", "native"):
            rows = [j for j in J if j["system"] == s and j["kind"] == kind]
            if rows:
                e[kind] = score_rows(rows)
                e[kind]["by_category"] = {c: score_rows([r for r in rows if r["category"] == c]) for c in CATS}
        A = [json.loads(line) for line in open(R / f"{s}_answers.jsonl")]
        lat = sorted(a["recall_secs"] for a in A)
        e["recall_latency_s"] = {"p50": round(statistics.median(lat), 3), "p95": round(lat[int(0.95 * (len(lat) - 1))], 3)}
        e["context_chars_p50"] = statistics.median(a["context_chars"] for a in A)
        ing = R / f"{s}_ingest.json"
        if ing.exists():
            e["ingest"] = {k: v for k, v in json.load(open(ing)).items() if k != "items"}
        out["systems"][s] = e
        r = e.get("reader", {})
        print(f"{s:16} score {r.get('accuracy_pct', 0):5.1f}  fully right {r.get('strict_correct_pct', 0):5.1f}  "
              f"abstain {r.get('abstain_ok')}  wrong {r.get('wrong')}  made-up {r.get('hallucinated')}  "
              f"missed {r.get('missed')}  recall p50 {e['recall_latency_s']['p50']}s")
    json.dump(out, open(R / "scorecard.json", "w"), indent=1)
    return out


if __name__ == "__main__":
    main()
