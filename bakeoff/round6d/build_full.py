"""Round 6d full-consolidation rerun: ADD a "full_consolidation" section to report/round6d_scorecard.json and a
"systems_full_consolidation" section to report/round6d_grades_by_question.json. The partial-consolidation data
already in both files (the first round 6d run) is left exactly as it is.

usage: python3 -I build_full.py <rerun dir> <repo dir>
Everything written here is read from the rerun's saved result files; nothing is typed in by hand.
"""
import json
import re
import statistics
import sys
from pathlib import Path

RUN = Path(sys.argv[1])
REPO = Path(sys.argv[2])
RES = RUN / "results"
L4 = RUN / "lme/results/l4"

ARMS = ("", "+tool", "-alltypes", "-alltypes+tool", "-nativefinal")
MODEL = {"g3": "Gemma 3 12B", "g4": "Gemma 4 E2B"}


def jl(p):
    return [json.loads(x) for x in open(p) if x.strip()]


def metrics(text):
    out = {}
    for k in ("prompt_tokens_total", "tokens_predicted_total", "prompt_seconds_total", "tokens_predicted_seconds_total",
              "n_decode_total"):
        m = re.search(rf"llamacpp:{k} ([0-9.e+]+)", text)
        if m:
            out[k] = float(m.group(1))
    return out


def lab(r):
    a = r["autoeval_label"]
    return bool(a["label"] if isinstance(a, dict) else a)


card_p = REPO / "report/round6d_scorecard.json"
grades_p = REPO / "report/round6d_grades_by_question.json"
card = json.load(open(card_p))
grades = json.load(open(grades_p))
assert "full_consolidation" not in card, "already built"

sc = json.load(open(RES / "scorecard.json"))["systems"]
judged = jl(RES / "judged.jsonl")
full = {
    "note": ("Round 6d rerun to FULL consolidation (Dec 9-10 2026): same Hindsight 1.3.1, llama.cpp b13069, GGUFs, "
             "plugin replay of the 321-item corpus, 42 frozen questions, Haiku reader and judge. One g6e.xlarge per "
             "model. Every bank was drained to pending_consolidation=0 and failed consolidations were re-run once "
             "before any question was asked. Asks ran at 8 x 32k llama.cpp slots as in the first run; reflect "
             "overflows were retried at 64k (g4) / 1 x 128k (g3) as in the first run."),
    "systems": {}, "banks_at_ask": {}, "drain": {}, "tuning": jl(RES / "tuning_log.jsonl"),
    "llama_metrics": {}, "lme": {}, "partial_for_comparison": {},
}

for t in ("g3", "g4"):
    for a in ARMS:
        s = f"hindsight-aws-{t}{a}"
        m = sc[s]["reader"]
        mode = "native" if "nativefinal" in a else "reader"
        ans = jl(RES / f"{s}_answers.jsonl")
        ctx = [x.get("context_chars", 0) for x in ans] if mode == "reader" else []
        secs = [x.get("recall_secs") for x in ans if isinstance(x.get("recall_secs"), (int, float))]
        full["systems"][s] = {
            "name": card["systems"][s]["name"], "mode": mode,
            "accuracy_pct": m["accuracy_pct"], "strict_correct_pct": m["strict_correct_pct"],
            "abstain_ok": m["abstain_ok"], "hallucinated": m["hallucinated"], "wrong": m["wrong"],
            "stale": m["stale"], "missed": m["missed"], "labels": m["labels"],
            "by_category": {c: x["accuracy_pct"] for c, x in m["by_category"].items()},
            "reader_context_chars_median": statistics.median(ctx) if ctx else None,
            "recall_or_reflect_secs_p50": round(statistics.median(secs), 1) if secs else None,
            "recall_or_reflect_secs_p95": round(sorted(secs)[int(0.95 * (len(secs) - 1))], 1) if secs else None,
        }
        p = card["systems"][s]
        full["partial_for_comparison"][s] = {k: p[k] for k in ("accuracy_pct", "strict_correct_pct", "abstain_ok",
                                                                "hallucinated")}
    keep = ("total_documents", "total_nodes", "total_links", "total_observations", "pending_consolidation",
            "failed_consolidation")
    st = json.load(open(RES / f"hindsight-aws-{t}_status_at_ask.json"))
    dr = json.load(open(RES / f"hindsight-aws-{t}_status_drained.json"))
    rc = json.load(open(RES / f"hindsight-aws-{t}_recover.json"))
    full["banks_at_ask"][t] = {k: st.get(k) for k in keep}
    t0, t1, t2 = (int(open(RES / f"hindsight-aws-{t}_t{i}").read()) for i in range(3))
    full["drain"][t] = {
        "failed_when_drained": dr.get("failed_consolidation"), "recover_retried": rc.get("retried_count"),
        "failed_after_one_recover_pass": st.get("failed_consolidation"),
        "drain_wall_h_after_ingest": round((t2 - t1) / 3600, 2),
        "partial_run_pending_at_grading": card["banks_at_ask"][t].get("pending_consolidation"),
    }
    rq = [x.strip() for x in open(RES / f"hindsight-aws-{t}-retry-qids.txt") if x.strip()]
    rr = jl(RES / f"hindsight-aws-{t}-native-retry.jsonl")
    ok = [r["qid"] for r in rr if not str(r["raw"].get("result", "")).lstrip().startswith('{"error"')]
    full["systems"][f"hindsight-aws-{t}-nativefinal"]["reflect_overflow_at_32k"] = {
        "n": len(rq), "qids": rq, "retried_at_ctx": "131072 (1 slot)" if t == "g3" else "65536",
        "ok_after_retry": len(ok)}
    lm = {f.stem.split("_llama_metrics")[-1].lstrip("_") or "after_asks": metrics(f.read_text())
          for f in sorted(RES.glob(f"hindsight-aws-{t}_llama_metrics*.txt"))}
    full["llama_metrics"][t] = {k: v for k, v in lm.items() if any(v.values())}  # drop windows right after a restart
full["llama_metrics_note"] = ("llama.cpp counters reset at every llama-server restart, so each entry covers only the "
                              "window since the previous restart. Not totals.")

# LongMemEval-S 10 (Gemma 4 E2B banks on the g4 instance, fully drained before asking)
snap = jl(L4 / "lme_snap_at_ask.jsonl")[-1]["docs_nodes_pendcons_obs_liveops_failed"]
full["lme"]["banks_at_ask"] = {
    "banks": len(snap), **{k: sum(v[i] for v in snap.values()) for i, k in enumerate(
        ("total_documents", "total_nodes", "pending_consolidation", "total_observations", "live_ops",
         "failed_consolidation"))}}
full["lme"]["recover"] = jl(L4 / "recover.jsonl")
full["lme"]["hindsight_l4_10"] = json.load(open(L4 / "hindsight_score.json"))
full["lme"]["hindsight_reflect_l4_10_at_32k"] = json.load(open(L4 / "hindsight-reflect_score.json"))
full["lme"]["hindsight_reflect_l4_10_final"] = json.load(open(L4 / "hindsight-reflectfinal-strict_score.json"))
full["lme"]["hindsight_reflect_l4_10_full_rejudge"] = json.load(open(L4 / "hindsight-reflectfinal_score.json"))
pq = {}
for arm, f in (("hindsight", "hindsight_eval.jsonl"), ("hindsight-reflect-final", "hindsight-reflectfinal-strict_eval.jsonl")):
    for r in jl(L4 / f):
        pq.setdefault(r["question_id"], {})[arm] = lab(r)
full["lme"]["per_question_10"] = pq

pu = jl(RUN / "proxy/logs/proxy-usage.jsonl")
full["proxy_total"] = {"calls": len(pu), "errors": sum(1 for x in pu if x.get("error")),
                       "input_tokens": sum(x.get("inp", 0) + x.get("cache_read", 0) + x.get("cache_write", 0) for x in pu),
                       "output_tokens": sum(x.get("out", 0) for x in pu),
                       "api_equivalent_usd": round(sum(x.get("usd_list", 0) for x in pu), 2)}

card["note"] += (" The top-level systems/banks_at_ask/lme sections are the FIRST run, graded at PARTIAL "
                 "consolidation; full_consolidation holds the rerun graded after the queues drained.")
card["full_consolidation"] = full

grades["systems_full_consolidation"] = {}
for s in full["systems"]:
    g = {r["qid"]: r["label"] for r in judged if r["system"] == s}
    assert len(g) == 42, (s, len(g))
    grades["systems_full_consolidation"][s] = {"name": full["systems"][s]["name"], "grades": dict(sorted(g.items()))}
grades["labels"] += (" systems = first run, PARTIAL consolidation; systems_full_consolidation = rerun after the "
                     "queues drained.")

card_p.write_text(json.dumps(card, indent=1) + "\n")
grades_p.write_text(json.dumps(grades, indent=1) + "\n")
for s, v in full["systems"].items():
    p = full["partial_for_comparison"][s]
    print(f"{s:32s} partial {p['accuracy_pct']:5} full {v['accuracy_pct']:5} strict {v['strict_correct_pct']:5} "
          f"abst {v['abstain_ok']} made-up {v['hallucinated']} p50 {v['recall_or_reflect_secs_p50']} "
          f"ctx {v['reader_context_chars_median']}")
print(json.dumps(full["banks_at_ask"]), json.dumps(full["drain"]))
print({s: v.get("reflect_overflow_at_32k") for s, v in full["systems"].items() if "native" in s})
print(json.dumps({k: v for k, v in full["lme"].items() if k not in ("per_question_10", "recover")}))
print(json.dumps(full["lme"]["per_question_10"]))
print(full["proxy_total"], json.dumps(full["llama_metrics"]))
