"""Round 6 report tables (markdown) from the stats JSON files.
  python3 -I r6_tables.py <stats_r6_haiku.json> <stats_r6_gpt.json> <r6_rows.jsonl> <stats_haiku_judge.json> <out.md>
"""
import json
import statistics as st
import sys
from collections import defaultdict

H6, G6, ROWS, HALL, OUT = sys.argv[1:6]
NAMES = {
    "vault": "Vault export + BM25",
    "grep": "Plain .md + ripgrep",
    "session_search": "Hermes `session_search`",
    "agentsview_fts": "agentsview (FTS)",
    "hindsight-sync": "Hindsight auto-recall (`recall_sync: true`)",
    "hindsight": "Hindsight auto-recall (defaults) ¹",
    "hindsight+tool": "Hindsight `hindsight_recall` tool",
    "hindsight-own": "Hindsight `reflect` (own answer)",
    "holo-factstore": "Holographic auto-recall (fact store) ¹",
    "holo-factstore+tool": "Holographic `fact_store` tool",
    "uteke-remember+tool": "Uteke `uteke_recall` tool",
    "membukkit-best+tool": "MemBukkit `memory_search` (cut in returned order)",
    "membukkit-best+fit": "MemBukkit `memory_search` (largest top_k that fits)",
}


def load(p):
    d = json.load(open(p))
    arms = d if isinstance(d, list) else d.get("arms", d)
    return list(arms.values()) if isinstance(arms, dict) else arms


h6, g6 = load(H6), load(G6)
gidx = {(a["round"], a["system"]): a for a in g6}
ctx = defaultdict(list)
for l in open(ROWS):
    r = json.loads(l)
    ctx[(r["round"], r["system"])].append(r.get("context_chars") or 0)

out = []


def fmt_p(p):
    return "<0.001" if p is not None and p < 0.001 else (f"{p:.3f}" if p is not None else "–")


def table(rnd, title, qt_cols):
    arms = sorted([a for a in h6 if a["round"] == rnd], key=lambda a: -a["score"])
    if not arms:
        return
    out.append(f"#### {title}\n")
    hdr = "| System | Score | 95% CI | Δ vs vault (95% CI) | p (paired bootstrap) | McNemar p | " + \
          " | ".join(qt_cols) + " | Trick | Context chars p50 | 2nd judge (GPT) |"
    out.append(hdr)
    out.append("|" + "---|" * (hdr.count("|") - 1))
    for a in arms:
        vv = a.get("vs_vault") or {}
        g = gidx.get((rnd, a["system"]))
        qt = [str(a["by_qtype"].get(c, "–")) for c in qt_cols]
        c = ctx.get((rnd, a["system"])) or [0]
        diff = f"{vv['diff']:+.1f} ({vv['ci95'][0]:+.1f} to {vv['ci95'][1]:+.1f})" if vv else "–"
        name = NAMES.get(a["system"], a["system"])
        if rnd.endswith("native") and a["system"] == "membukkit-best+tool":
            name = "MemBukkit `memory_search` (top_k 10, as returned)"

        if a["system"] == "vault":
            name = f"**{name}**"
        out.append(f"| {name} | **{a['score']}** | {a['ci95'][0]}–{a['ci95'][1]} | {diff} | "
                   f"{fmt_p(vv.get('p_paired_bootstrap'))} | {fmt_p((vv.get('mcnemar_correct') or {}).get('p_exact'))} | "
                   + " | ".join(qt) + f" | {a['by_qtype'].get('trick_abstain_ok')} | {int(st.median(c)):,} | "
                   f"{g['score'] if g else '–'} |")
    out.append("")


QT42 = ["exact_identifier", "decision_rule", "people_approval", "changed_fact"]
QTN = ["paraphrase", "now"]
table("r6-8k", "Item 1a: 42 original questions, every system cut to 8,000 characters", QT42)
table("r6-33k", "Item 1b: 42 original questions, every system cut or padded to 33,000 characters", QT42)
table("r6new-native", "Item 3a: 20 new questions, each system at its own default depth", QTN)
table("r6new-8k", "Item 3b: 20 new questions at 8,000 characters", QTN)
table("r6new-33k", "Item 3c: 20 new questions at 33,000 characters", QTN)
table("r6new-own", "Item 3d: 20 new questions, the system's own answer", QTN)

# item 2: per-question-type breakdown for every arm in rounds 3-5b
hall = load(HALL)
out.append("#### Item 2: score by question type, every judged arm in rounds 3–5b (Haiku judge, after hand overrides)\n")
out.append("| Round | System | Score | 95% CI | Exact identifiers (13) | Decisions / rules (9) | People / approvals (8) | "
           "Changed facts (7) | Trick (5) | Δ vs same-round vault | p (paired) |")
out.append("|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|")
for a in sorted(hall, key=lambda a: (a["round"], -a["score"])):
    q = a["by_qtype"]
    vv = a.get("vs_vault") or {}
    out.append(f"| {a['round']} | {a['system']} | {a['score']} | {a['ci95'][0]}–{a['ci95'][1]} | "
               + " | ".join(str(q.get(c, "–")) for c in QT42) + f" | {q.get('trick_abstain_ok')} | "
               f"{vv.get('diff', '–') if vv else '–'} | {fmt_p(vv.get('p_paired_bootstrap')) if vv else '–'} |")
out.append("")
open(OUT, "w").write("\n".join(out) + "\n")
print(OUT, len(out), "lines")
