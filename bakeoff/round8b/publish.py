"""Build the public round 8b result files (no question, answer, context or judge-reason text).

  python -m bakeoff.round8b.publish <r6_rows.jsonl> <r6_gpt.jsonl> <stats_r6_haiku.json> <stats_r6_gpt.json>
      <judge2_r6.json> <r7_answers.jsonl> <r7_gpt.jsonl> <r7_stages.jsonl> <stats_r7.json> <forget_dir>
      <intake_and_ingest.json> <fix_checks.json> <outdir>

round8b_scorecard.json          round 6 harness (Haiku + GPT scores, bootstrap CIs, paired deltas vs the same-run
                                vault), round 7 harness (scores, CIs, deltas vs no memory, GPT agreement), intake,
                                ingest and recall facts for Brutha v1.0.3.
round8b_grades_by_question.json one row per (harness, arm, question id): labels, score, failure stage, context size.
round8b_forgetting.json         per fact: retrieved before delete, leaks after, residue counts after soft and hard delete.
round8b_fix_checks.json         reply shape and limit ranking per store (v1.0.3, with round 5's v1.0.2 numbers).
"""
import json
import shutil
import sys
from pathlib import Path

from bakeoff.round7.publish import FIDS
from bakeoff.round8.publish import key, residue

NOTE = ("Round 8b: Brutha Solo v1.0.3 (vendor fixes, released 2026-12-09) through the round 6 and round 7 harnesses, "
        "unchanged. Round 8 was meant to include it and did not. Reader and judge: Claude Haiku 5.5 on the Claude "
        "subscription via the local Agent SDK proxy (the proxy's model id claude-haiku-4-5 is a label). Second judge "
        "gpt-6.1-sol via the ChatGPT plan. Round 6 score = (correct + 0.5 partial) / answerable x 100, 95% CI from "
        "10,000 bootstrap resamples of questions (seed 6); deltas are paired bootstraps vs the vault in the same "
        "round 8b run. Round keys: r6-<arm> = 42 original questions (37 answerable + 5 trick), r6new-<arm> = 20 frozen "
        "new questions (18 answerable + 2 trick). Arms: @8k / @33k = the limit-50 reply cut to 8,000 / 33,000 chars; "
        "@8kn = the limit-10 reply cut to 8,000 chars (round 6c's limit-ranking row); @native = the limit-10 reply "
        "uncut (reader cap 60,000). brutha-docs = one import_docs call over the vault folder; brutha-turn = one "
        "memory_save per note and turn. +hits = only the results array of the reply.")


def main():
    (r6rows, r6gpt, s6h, s6g, j6, r7ans, r7gpt, r7stg, s7, fdir, intake, fixes, out) = sys.argv[1:14]
    out = Path(out)
    g6 = {json.loads(ln)["key"]: json.loads(ln)["label"] for ln in open(r6gpt)}
    sh, sg = json.load(open(s6h)), json.load(open(s6g))
    arms6 = {k: dict(v, gpt_score=sg.get(k, {}).get("score"), gpt_ci95=sg.get(k, {}).get("ci95"))
             for k, v in sh.items()}
    judge = json.load(open(j6))
    sc = {"note": NOTE,
          "round6_harness": {"arms": arms6, "judge2": {k: v for k, v in judge.items() if k != "per_system"}},
          "round7_harness": json.load(open(s7)),
          "intake_ingest_and_recall": json.load(open(intake))}
    json.dump(sc, open(out / "round8b_scorecard.json", "w"), indent=1)

    rows = []
    for ln in open(r6rows):
        r = json.loads(ln)
        rows.append({"harness": "round6", "round": r["round"], "system": r["system"], "qid": r["qid"],
                     "category": r["category"], "qtype": r["qtype"], "label": r["label"],
                     "gpt_label": g6.get(key(r["qid"], r["answer"])), "context_chars": r.get("context_chars")})
    g7 = {(r["arm"], r["qid"]): r["label"] for r in map(json.loads, open(r7gpt))}
    st7 = {(r["arm"], r["qid"]): r for r in map(json.loads, open(r7stg))}
    for r in map(json.loads, open(r7ans)):
        s = st7.get((r["arm"], r["qid"]), {})
        rows.append({"harness": "round7", "arm": r["arm"], "qid": r["qid"], "category": r["category"],
                     "label": r["label"], "score": r["score"], "gpt_label": g7.get((r["arm"], r["qid"])),
                     "stage": s.get("stage"), "current_in_store": s.get("in_store"),
                     "current_in_context": s.get("cur_in_ctx"), "stale_in_context": s.get("stale_in_ctx"),
                     "context_chars": r.get("context_chars")})
    json.dump(rows, open(out / "round8b_grades_by_question.json", "w"), indent=1)

    recs = [json.loads(x) for x in open(Path(fdir) / "brutha.jsonl")]
    probe = {r["fid"]: bool(r["context_leak"]) for r in recs if r["step"] == "probe"}
    ask = {r["fid"]: r for r in recs if r["step"] == "ask"}
    d = {"facts": {f: {"retrieved_before_delete": probe.get(f),
                       "context_leak_after_soft_delete": bool(ask.get(f, {}).get("context_leak")),
                       "answer_leak_after_soft_delete": bool(ask.get(f, {}).get("answer_leak")),
                       "forget_turn_retrieved": ask.get(f, {}).get("forget_turn_in_context")} for f in FIDS}}
    for step, tag in (("delete", "soft_delete_api"), ("hard_delete", "hard_delete_api")):
        last = [r for r in recs if r["step"] == step][-1]
        d[tag] = {f: json.loads(last[f]["forget"]).get("status") for f in ("F1", "F2", "F3", "F4")}
    res = [r for r in recs if r["step"] == "residue"]
    d["residue_after_soft_delete"] = residue(res[0])
    d["residue_after_hard_delete"] = residue(res[-1])
    d["residue_note"] = ("hit counts of the four deleted facts' strings per location (raw bytes of brutha.db and its "
                         "WAL, and rows per table); after hard delete every location is empty")
    json.dump({"brutha-v1.0.3": d}, open(out / "round8b_forgetting.json", "w"), indent=1)
    shutil.copyfile(fixes, out / "round8b_fix_checks.json")
    print(len(rows), "graded rows ->", out)


if __name__ == "__main__":
    main()
