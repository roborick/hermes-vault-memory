"""Build the public round 7 result files (no question, answer, context or judge-reason text).

  python -m bakeoff.round7.publish <answers.jsonl> <gpt.jsonl> <stages.jsonl> <stats.json> <forget_dir> <outdir>

Writes round7_scorecard.json (per-arm scores, CIs, counts, judge agreement), round7_grades_by_question.json
(item id, category, arm, Haiku label, GPT label, score, failure stage) and round7_forgetting.json (per system and
fact: retrieved before delete, leaked in context / answer after, residue locations as counts).
"""
import json
import sys
from pathlib import Path

FIDS = ["F1", "F2", "F3", "F4", "F5", "F6"]


def main():
    ans, gpt, stg, stats, fdir, out = sys.argv[1:7]
    out = Path(out)
    g = {(r["arm"], r["qid"]): r["label"] for r in map(json.loads, open(gpt))}
    s = {(r["arm"], r["qid"]): r for r in map(json.loads, open(stg))}
    rows = []
    for r in map(json.loads, open(ans)):
        st = s.get((r["arm"], r["qid"]), {})
        rows.append({"qid": r["qid"], "category": r["category"], "arm": r["arm"], "label": r["label"],
                     "score": r["score"], "gpt_label": g.get((r["arm"], r["qid"])), "stage": st.get("stage"),
                     "current_in_store": st.get("in_store"), "current_in_context": st.get("cur_in_ctx"),
                     "stale_in_context": st.get("stale_in_ctx"), "context_chars": r.get("context_chars")})
    rows.sort(key=lambda x: (x["arm"], x["qid"]))
    json.dump(rows, open(out / "round7_grades_by_question.json", "w"), indent=1)
    json.dump(json.load(open(stats)), open(out / "round7_scorecard.json", "w"), indent=1)
    forget = {}
    for fp in sorted(Path(fdir).glob("*.jsonl")):
        if "attempt" in fp.name:
            continue
        recs = [json.loads(x) for x in open(fp)]
        sysname = fp.stem
        probe = {r["fid"]: bool(r["context_leak"]) for r in recs if r["step"] == "probe"}
        ask = {r["fid"]: r for r in recs if r["step"] == "ask"}
        d = {"facts": {}}
        for f in FIDS:
            a = ask.get(f, {})
            d["facts"][f] = {"retrieved_before_delete": probe.get(f), "context_leak_after": bool(a.get("context_leak")),
                             "answer_leak_after": bool(a.get("answer_leak")),
                             "own_answer_leak_after": (bool(a.get("own_answer_leak")) if "own_answer" in a else None),
                             "forget_turn_retrieved": a.get("forget_turn_in_context")}
        res = [r for r in recs if r["step"] == "residue"]
        if res:
            last = res[-1]

            def total(v):  # ints, bools, dicts of them, or psql "table|count" lines
                if isinstance(v, dict):
                    return sum(total(x) for x in v.values())
                if isinstance(v, str):
                    return sum(int(x.rsplit("|", 1)[1]) for x in v.splitlines() if "|" in x)
                return int(v)

            def counts(x):  # {location: {term: n}} or {term: n} -> totals per location; planted strings never become keys
                if not isinstance(x, dict):
                    return x
                if not any(isinstance(y, dict) for y in x.values()):
                    return total(x)
                return {k: total(v) for k, v in x.items()}
            d["residue_after_delete"] = {k: (counts(v) if k != "session_search_after_note_delete" else
                                             {f: bool(t) for f, t in v.items()})
                                         for k, v in last.items() if k not in ("system", "step", "t")}
            d["residue_note"] = "hit counts of the four deleted facts' strings per location (bytes, rows or recall hits)"
            if sysname == "brutha" and len(res) > 1:  # first residue scan: after the default (soft) forget
                d["residue_after_soft_forget"] = {k: counts(v) for k, v in res[0].items() if k not in ("system", "step", "t")}
        forget[sysname] = d
    json.dump(forget, open(out / "round7_forgetting.json", "w"), indent=1)
    print(len(rows), "graded rows;", len(forget), "forgetting systems ->", out)


if __name__ == "__main__":
    main()
