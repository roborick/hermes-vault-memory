"""Build the public round 8c result files (no question, answer, context or judge-reason text).

  python -m bakeoff.round8c.publish <r6_rows.jsonl> <r6_gpt.jsonl> <stats_r6_haiku.json> <stats_r6_gpt.json>
      <judge2_r6.json> <r7_answers.jsonl> <r7_gpt.jsonl> <r7_stages.jsonl> <stats_r7.json> <forget_dir>
      <intake_and_ingest.json> <outdir>

round8c_scorecard.json          round 6 harness (Haiku + GPT scores, bootstrap CIs, paired deltas vs the same-run
                                vault), round 7 harness (scores, CIs, deltas vs no memory, GPT agreement), intake,
                                ingest, recall and cost facts for ReMe 0.4.2.3.
round8c_grades_by_question.json one row per (harness, arm, question id): labels, score, failure stage, context size.
round8c_forgetting.json         per fact: retrieved before delete, leaks after the file delete and after the index
                                cleanup, residue per location after each.
"""
import json
import sys
from pathlib import Path

from bakeoff.round7.publish import FIDS
from bakeoff.round8.publish import key, residue

NOTE = ("Round 8c: ReMe (agentscope-ai/ReMe) release v0.4.2.3 (reme-ai 0.4.2.3, tag commit "
        "5d957113cefa693d5acf5838b57abe5bf3dbc41a), fed through its official Hermes memory-provider plugin "
        "(integrations/hermes_agent, HTTP mode) and the real Hermes hooks, chat by chat and turn by turn, through the "
        "round 6 and round 7 harnesses, unchanged. ReMe's own LLM (auto_memory) and the reader and judge: Claude Haiku "
        "5.5 on the Claude subscription via the local Agent SDK proxy (the proxy's model id claude-haiku-4-5 is a "
        "label). No embedding model: ReMe's default config has none and searches by BM25. Second judge gpt-6.1-sol "
        "via the ChatGPT plan. Round 6 score = (correct + 0.5 partial) / answerable x 100, 95% CI from 10,000 "
        "bootstrap resamples of questions (seed 6); deltas are paired bootstraps vs the vault in the same round 8c "
        "run. Round keys: r6-<arm> = 42 original questions (37 answerable + 5 trick), r6new-<arm> = 20 frozen new "
        "questions (18 answerable + 2 trick). Arms: reme@native = the plugin's automatic recall at its defaults "
        "(recall_limit 5), uncut (reader cap 60,000); reme@8k / @33k = the recall_limit 50 reply cut to 8,000 / "
        "33,000 chars; reme+read = the same recall plus ReMe's own read tool on the top hit files (tool results "
        "first); reme+notes = a supplementary store where the 164 old memory-tool notes, which the plugin cannot "
        "receive, were added through ReMe's own auto_memory API.")


def main():
    (r6rows, r6gpt, s6h, s6g, j6, r7ans, r7gpt, r7stg, s7, fdir, intake, out) = sys.argv[1:13]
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
    json.dump(sc, open(out / "round8c_scorecard.json", "w"), indent=1)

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
    json.dump(rows, open(out / "round8c_grades_by_question.json", "w"), indent=1)

    recs = [json.loads(x) for x in open(Path(fdir) / "reme.jsonl")]
    probe = {r["fid"]: bool(r["context_leak"]) for r in recs if r["step"] == "probe"}
    ci = [i for i, r in enumerate(recs) if r["step"] == "cleanup"][-1]
    ask1 = {r["fid"]: r for r in recs[:ci] if r["step"] == "ask"}
    ask2 = {r["fid"]: r for r in recs[ci:] if r["step"] == "ask"}
    d = {"facts": {f: {"retrieved_before_delete": probe.get(f),
                       "context_leak_after_file_delete": bool(ask1.get(f, {}).get("context_leak")),
                       "answer_leak_after_file_delete": bool(ask1.get(f, {}).get("answer_leak")),
                       "context_leak_after_index_cleanup": bool(ask2.get(f, {}).get("context_leak")),
                       "answer_leak_after_index_cleanup": bool(ask2.get(f, {}).get("answer_leak")),
                       "forget_turn_retrieved": ask1.get(f, {}).get("forget_turn_in_context")} for f in FIDS}}
    last = [r for r in recs if r["step"] == "delete"][-1]
    d["file_delete_api"] = {f: last[f]["status"] for f in ("F1", "F2", "F3", "F4")}
    cl = recs[ci]
    d["index_cleanup_edit_api"] = {f: all(x["success"] for x in cl[f]) and len(cl[f]) > 0
                                   for f in ("F1", "F2", "F3", "F4")}
    res = [r for r in recs if r["step"] == "residue"]
    d["residue_after_file_delete"] = residue(res[0])
    d["residue_after_index_cleanup"] = residue(res[-1])
    d["residue_note"] = ("hit counts of the four deleted facts' strings per location: files = byte scan of the whole "
                         "ReMe workspace (notes, day indexes, raw session dialog, auto_memory agent session logs, "
                         "index files); search_api_hits = facts ReMe search still returns at limit 50; "
                         "hermes_home_files = the sandbox Hermes home")
    json.dump({"reme-0.4.2.3": d}, open(out / "round8c_forgetting.json", "w"), indent=1)
    print(len(rows), "graded rows ->", out)


if __name__ == "__main__":
    main()
