"""Build the public round 8 result files (no question, answer, context or judge-reason text).

  python -m bakeoff.round8.publish <r6_rows.jsonl> <r6_gpt.jsonl> <stats_r6_haiku.json> <stats_r6_gpt.json>
      <judge2_r6.json> <r7_answers.jsonl> <r7_gpt.jsonl> <r7_stages.jsonl> <stats_r7.json> <forget_dir> <ingest.json> <outdir>

round8_scorecard.json        round 6 harness (Haiku + GPT scores, bootstrap CIs, paired deltas vs the same-run vault),
                             round 7 harness (scores, CIs, deltas vs no memory, GPT agreement), ingest and recall facts.
round8_grades_by_question.json  one row per (harness, arm, question id): labels, score, failure stage, context size.
round8_forgetting.json       per system and fact: retrieved before delete, leaks after, residue counts per location;
                             nyx has both states: quarantined (after nyx_forget) and purged (owner-only erase).
"""
import hashlib
import json
import sys
from pathlib import Path

from bakeoff.round7.publish import FIDS


def key(q, a):
    return hashlib.sha1((q + "\x00" + a.strip()).encode()).hexdigest()[:16]


def total(v):
    if isinstance(v, dict):
        return sum(total(x) for x in v.values())
    if isinstance(v, list):
        return len(v)
    return int(v)


def counts(x):
    if not isinstance(x, dict):
        return x
    if not any(isinstance(y, dict) for y in x.values()):
        return total(x)
    return {k: total(v) for k, v in x.items()}


def residue(rec):
    out = {}
    for k, v in rec.items():
        if k in ("system", "step", "t"):
            continue
        if k == "quarantine_list":
            out["quarantine_items"] = len((v or {}).get("items") or [])
        elif k == "search_api":
            out["search_api_hits"] = sum(bool(x) for x in v.values())
        else:
            out[k] = counts(v)
    return out


def main():
    (r6rows, r6gpt, s6h, s6g, j6, r7ans, r7gpt, r7stg, s7, fdir, ingest, out) = sys.argv[1:13]
    out = Path(out)
    g6 = {json.loads(ln)["key"]: json.loads(ln)["label"] for ln in open(r6gpt)}
    sh, sg = json.load(open(s6h)), json.load(open(s6g))
    arms6 = {}
    for k, v in sh.items():
        arms6[k] = dict(v, gpt_score=sg.get(k, {}).get("score"), gpt_ci95=sg.get(k, {}).get("ci95"))
    judge = json.load(open(j6))
    sc = {
        "note": ("Round 8: catalog memory plugins mdvault (SHA 46de6b4) and nyx (SHA 101a64d) through the round 6 and "
                 "round 7 harnesses, unchanged. Reader and judge: Claude Haiku 5.5 on the Claude subscription via the "
                 "local Agent SDK proxy (the proxy's model id claude-haiku-4-5 is a label). Second judge gpt-6.1-sol "
                 "via the ChatGPT plan. Round 6 score = (correct + 0.5 partial) / answerable x 100, 95% CI from 10,000 "
                 "bootstrap resamples of questions (seed 6); deltas are paired bootstraps vs the vault in the same "
                 "round 8 run. Round keys: r6-<arm> = 42 original questions (37 answerable + 5 trick), r6new-<arm> = "
                 "20 frozen new questions (18 answerable + 2 trick)."),
        "round6_harness": {"arms": arms6, "judge2": {k: v for k, v in judge.items() if k != "per_system"}},
        "round7_harness": json.load(open(s7)),
        "ingest_and_recall": json.load(open(ingest)),
    }
    json.dump(sc, open(out / "round8_scorecard.json", "w"), indent=1)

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
    json.dump(rows, open(out / "round8_grades_by_question.json", "w"), indent=1)

    forget = {}
    for fp in sorted(Path(fdir).glob("*.jsonl")):
        recs = [json.loads(x) for x in open(fp)]
        probe = {r["fid"]: bool(r["context_leak"]) for r in recs if r["step"] == "probe"}
        d = {"facts": {}}
        for step, tag in (("ask", "after_delete"), ("ask_purged", "after_purge")):
            ask = {r["fid"]: r for r in recs if r["step"] == step}
            if not ask:
                continue
            for f in FIDS:
                a = ask.get(f, {})
                e = d["facts"].setdefault(f, {"retrieved_before_delete": probe.get(f)})
                e[f"context_leak_{tag}"] = bool(a.get("context_leak"))
                if step == "ask":
                    e["answer_leak_after_delete"] = bool(a.get("answer_leak"))
                    e["forget_turn_retrieved"] = a.get("forget_turn_in_context")
        dl = [r for r in recs if r["step"] == "delete"]
        if dl:
            last = dl[-1]
            d["delete_api"] = {f: (json.loads(last[f]["confirm"]).get("status") if "confirm" in last[f]
                                   else ("note file deleted" if last[f].get("deleted") else "not found"))
                               for f in ("F1", "F2", "F3", "F4")}
        for step, tag in (("residue", "residue_after_delete"), ("residue_purged", "residue_after_purge")):
            rr = [r for r in recs if r["step"] == step]
            if rr:
                d[tag] = residue(rr[-1])
        pg = [r for r in recs if r["step"] == "purge"]
        if pg:
            rep = pg[-1]["report"]
            d["purge"] = {k: rep.get(k) for k in ("selected", "applied", "purged", "vacuumed")}
        d["residue_note"] = "hit counts of the four deleted facts' strings per location (bytes, rows or recall hits)"
        forget[fp.stem] = d
    json.dump(forget, open(out / "round8_forgetting.json", "w"), indent=1)
    print(len(rows), "graded rows;", len(forget), "forgetting systems ->", out)


if __name__ == "__main__":
    main()
