"""Round 6d: build report/round6d_scorecard.json + round6d_grades_by_question.json from the saved result files.

usage: python3 -I build_r7.py <R7 dir> <repo dir>
Everything printed and written here is read from files; nothing is typed in by hand.
"""
import json
import os
import re
import statistics
import sys
from pathlib import Path

R7 = Path(sys.argv[1])
REPO = Path(sys.argv[2])
RES = R7 / "results"
R3 = Path(os.environ.get("R3_RESULTS", "round3/results"))

SYSTEMS = {
    "vault": "Control: vault-memory plugin index (FTS5 BM25), top 8 notes -> shared reader, round-4 export",
    "hindsight-aws-g4": "Gemma 4 E2B: plugin defaults, auto-recall -> shared reader",
    "hindsight-aws-g4+tool": "Gemma 4 E2B: defaults + hindsight_recall tool -> shared reader",
    "hindsight-aws-g4-alltypes": "Gemma 4 E2B: recall_types=observation,world,experience, auto-recall -> reader",
    "hindsight-aws-g4-alltypes+tool": "Gemma 4 E2B: all fact types + hindsight_recall tool -> reader",
    "hindsight-aws-g4-nativefinal": "Gemma 4 E2B: Hindsight's own answer (hindsight_reflect)",
    "hindsight-aws-g3": "Gemma 3 12B: plugin defaults, auto-recall -> shared reader",
    "hindsight-aws-g3+tool": "Gemma 3 12B: defaults + hindsight_recall tool -> shared reader",
    "hindsight-aws-g3-alltypes": "Gemma 3 12B: all fact types, auto-recall -> reader",
    "hindsight-aws-g3-alltypes+tool": "Gemma 3 12B: all fact types + hindsight_recall tool -> reader",
    "hindsight-aws-g3-nativefinal": "Gemma 3 12B: Hindsight's own answer (hindsight_reflect)",
}


def jl(p):
    return [json.loads(x) for x in open(p) if x.strip()]


def metrics(text):
    out = {}
    for k in ("prompt_tokens_total", "tokens_predicted_total", "prompt_seconds_total", "tokens_predicted_seconds_total",
              "n_decode_total", "requests_processing"):
        m = re.search(rf"llamacpp:{k} ([0-9.e+]+)", text)
        if m:
            out[k] = float(m.group(1))
    return out


judged = [r for r in jl(RES / "judged.jsonl") if r["system"] in SYSTEMS]
sc = json.load(open(RES / "scorecard.json"))["systems"]
card = {"note": ("Round 6d: Hindsight 1.3.1 with local open-weight models (llama.cpp b13069 on one AWS g6e.xlarge, "
                 "NVIDIA L40S 48 GB, in the repo owner's own AWS account). Same corpus and 42 frozen questions as rounds "
                 "3-6 (37 answerable, 5 trick). Ingest, consolidation and Hindsight's own reflect ran on the local "
                 "models; the shared reader and judge stayed Claude Haiku 4.5 on the Mac via the subscription. "
                 "Score = (correct + 0.5 partial) / 37. Treat differences under ~7 points as noise."),
        "round3_haiku_hindsight": {}, "systems": {}, "banks_at_ask": {}, "llama_metrics_at_end": {}, "llama_metrics_note": "counters reset at every llama-server restart; g3 covers 23:07Z-04:59Z (end of ingest), g4 covers the 64k restart after its first ask (01:39Z) to the end of its asks (~02:05Z). Partial windows, not totals.",
        "recall_types_default": "observation", "lme": {}}

r3sc = json.load(open(REPO / "report/round3_scorecard.json"))
for k, v in r3sc["arms"].items():
    if k.startswith("hindsight"):
        card["round3_haiku_hindsight"][k] = {f: v.get(f) for f in ("name", "score", "abstain", "made_up", "recall_p50_s")}

for s, name in SYSTEMS.items():
    v = sc[s]
    mode = "native" if "nativefinal" in s else "reader"
    m = v["reader"]  # nativefinal answers are Hindsight's own reflect text, judged through the same judge path
    ans = jl(RES / (s + "_answers.jsonl"))
    ctx = [a.get("context_chars", 0) for a in ans] if mode == "reader" else []
    secs = [a.get("recall_secs") for a in ans if isinstance(a.get("recall_secs"), (int, float))]
    card["systems"][s] = {
        "name": name, "mode": mode, "accuracy_pct": m["accuracy_pct"], "strict_correct_pct": m["strict_correct_pct"],
        "abstain_ok": m["abstain_ok"], "hallucinated": m["hallucinated"], "wrong": m["wrong"], "stale": m["stale"],
        "missed": m["missed"], "labels": m["labels"],
        "by_category": {c: x["accuracy_pct"] for c, x in m["by_category"].items()},
        "reader_context_chars_median": statistics.median(ctx) if ctx else None,
        "recall_or_reflect_secs_p50": round(statistics.median(secs), 1) if secs else None,
        "recall_or_reflect_secs_p95": round(sorted(secs)[int(0.95 * (len(secs) - 1))], 1) if secs else None,
    }

for t in ("g3", "g4"):
    st = json.load(open(RES / f"hindsight-aws-{t}_status_at_ask.json"))
    keep = ("total_documents", "total_nodes", "total_links", "total_observations", "pending_consolidation",
            "failed_consolidation", "last_consolidated_at")
    card["banks_at_ask"][t] = {k: st.get(k) for k in keep}
    t0, t1, t2 = (int(open(RES / f"hindsight-aws-{t}_t{i}").read()) for i in range(3))
    card["banks_at_ask"][t]["ingest_wall_h_incl_pauses"] = round((t1 - t0) / 3600, 2)
    if t == "g4":  # consolidation kept running while the 5 g4 arms were asked (00:43Z-02:05Z)
        fs = json.load(open(RES / "hindsight-aws-g4_final_status.json"))
        card["banks_at_ask"][t]["after_all_asks"] = {k: fs.get(k) for k in keep}
    card["llama_metrics_at_end"][t] = metrics(open(RES / f"hindsight-aws-{t}_llama_metrics.txt").read())

# native retries
for t, ctxk in (("g3", "131072 (1 slot)"), ("g4", "65536")):
    rq = [x.strip() for x in open(RES / f"hindsight-aws-{t}-retry-qids.txt") if x.strip()]
    rr = jl(RES / f"hindsight-aws-{t}-native-retry.jsonl")
    ok = [r["qid"] for r in rr if not str(r["raw"].get("result", "")).lstrip().startswith('{"error"')]
    card["systems"][f"hindsight-aws-{t}-nativefinal"]["reflect_overflow_at_32k_or_64k"] = {
        "qids": rq, "retried_at_ctx": ctxk, "ok_after_retry": ok}

# proxy (Haiku, subscription)
pu = jl(R7 / "proxy/logs/proxy-usage.jsonl")
card["proxy_total"] = {"calls": len(pu), "errors": sum(1 for x in pu if x.get("error")),
                       "input_tokens": sum(x.get("inp", 0) + x.get("cache_read", 0) + x.get("cache_write", 0) for x in pu),
                       "output_tokens": sum(x.get("out", 0) for x in pu),
                       "api_equivalent_usd": round(sum(x.get("usd_list", 0) for x in pu), 2)}

# LongMemEval-S
for arm, files in (("vault_51", ["vault/vault_score.json"]), ("hindsight_l4_10", ["l4/hindsight_score.json"]),
                   ("hindsight_reflect_l4_10", ["l4/hindsight-reflect_score.json"])):
    card["lme"][arm] = json.load(open(R7 / "lme/results" / files[0]))
s10 = json.load(open(R7 / "lme/subset10.json"))["ids"]
ve = {r["question_id"]: r for r in jl(R7 / "lme/results/vault/vault_eval.jsonl")}


def lab(r):
    a = r["autoeval_label"]
    return bool(a["label"] if isinstance(a, dict) else a)


card["lme"]["vault_on_same_10"] = {"correct": sum(lab(ve[i]) for i in s10), "n": len(s10)}
r6 = {r["question_id"]: r for r in jl(Path(os.environ["R6"]) / "lme/results/vault_eval.jsonl")}
card["lme"]["round6_vault_gpt_judge_same_10"] = {"correct": sum(lab(r6[i]) for i in s10), "n": len(s10)}
card["lme"]["round6_vault_gpt_judge_same_51"] = {
    "correct": sum(lab(r6[i]) for i in json.load(open(R7 / "lme/subset.json"))["ids"]), "n": 51}
qtype = {r["question_id"]: r["question_type"] for r in r6.values()}
card["lme"]["per_question_10"] = {
    i: {"type": qtype[i] + ("+abstention" if i.endswith("_abs") else ""), "vault": lab(ve[i])} for i in s10}
for arm in ("hindsight", "hindsight-reflect"):
    for r in jl(R7 / f"lme/results/l4/{arm}_eval.jsonl"):
        if r["question_id"] in card["lme"]["per_question_10"]:
            card["lme"]["per_question_10"][r["question_id"]][arm] = lab(r)

grades = {"labels": "correct | partial | wrong | stale | missed | correct_abstain | hallucinated (made-up). Round 6d.",
          "systems": {}}
for s, name in SYSTEMS.items():
    g = {r["qid"]: r["label"] for r in judged if r["system"] == s}
    grades["systems"][s] = {"name": name, "grades": dict(sorted(g.items()))}
    assert len(g) == 42, (s, len(g))

(REPO / "report/round6d_scorecard.json").write_text(json.dumps(card, indent=1) + "\n")
(REPO / "report/round6d_grades_by_question.json").write_text(json.dumps(grades, indent=1) + "\n")
print(json.dumps({s: (v["accuracy_pct"], v["abstain_ok"], v["hallucinated"], v["reader_context_chars_median"],
                      v["recall_or_reflect_secs_p50"]) for s, v in card["systems"].items()}, indent=0))
print(json.dumps(card["banks_at_ask"], indent=0))
print(json.dumps(card["llama_metrics_at_end"]))
print(card["proxy_total"], json.dumps(card["round3_haiku_hindsight"]))
print(json.dumps({k: v for k, v in card["lme"].items() if k != "per_question_10"}))
print(json.dumps(card["lme"]["per_question_10"]))
print({s: card["systems"][s].get("reflect_overflow_at_32k_or_64k") for s in card["systems"] if "native" in s})
