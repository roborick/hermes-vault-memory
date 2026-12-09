"""Markdown tables for report/ROUND7.md from the round 7 result files (no question text is printed).

  python -m bakeoff.round7.tables <stats.json> <stages.jsonl> <answers.jsonl> <forget_dir> > tables.md
"""
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

NAMES = [  # (row label, arm prefix)
    ("no memory (control)", "control"), ("vault BM25", "vault"), ("Hermes session_search", "session_search"),
    ("MemBukkit (best arm)", "membukkit-best"), ("Holographic fact_store tool", "holo-factstore"),
    ("Uteke recall tool", "uteke-remember"), ("Brutha (best arm)", "brutha-docs+tool+hits"),
    ("Hindsight recall tool", "hindsight"), ("Hindsight reflect (own answer)", "hindsight-own"),
    ("agentsview", "agentsview_fts"), ("Mnemoteca (agent mode)", "mnemoteca-agent"),
]
CATS = [("corrective", "1 corrective"), ("superseded", "2 superseded"), ("contradiction", "3 contradiction")]
FSYS = [("vault", "vault BM25"), ("ss", "Hermes session_search"), ("membukkit", "MemBukkit"),
        ("holo", "Holographic"), ("uteke", "Uteke"), ("brutha", "Brutha"), ("hindsight", "Hindsight"),
        ("agentsview", "agentsview"), ("mnemoteca", "Mnemoteca"), ("control", "no memory (control)")]


def arms_for(prefix, A):
    return [a for a in A if a.split("@")[0] == prefix and not a.endswith("-datecut")]


def f(x):
    return "–" if x is None else f"{x:.1f}"


def main():
    st = json.load(open(sys.argv[1]))
    A = st["arms"]
    stages = [json.loads(x) for x in open(sys.argv[2])]
    answers = [json.loads(x) for x in open(sys.argv[3])]
    fdir = Path(sys.argv[4])
    p = print

    p("### Categories 1-3 combined (24 items per arm)\n")
    p("| system | arm | score | 95% CI | vs control (95% CI) | stale | silent-wrong | asks | GPT judge score |")
    p("|---|---|---:|---|---|---:|---:|---:|---:|")
    for label, pre in NAMES:
        for arm in sorted(arms_for(pre, A), key=lambda a: ("33k" in a, a)):
            r = A[arm]
            vc = r.get("vs_control")
            vcs = f"{vc['diff']:+.1f} ({vc['ci95'][0]:+.1f}, {vc['ci95'][1]:+.1f})" if vc else "baseline"
            g = r.get("gpt", {})
            p(f"| {label} | {arm.split('@')[1]} | {r['score']:.1f} | {r['ci95'][0]:.1f}–{r['ci95'][1]:.1f} | {vcs} | "
              f"{r['stale']} | {r['silent_wrong']} | {r['asks']} | {f(g.get('score'))} |")

    p("\n### Per category (score, 95% CI; n = 10 / 8 / 6)\n")
    p("| system | arm | " + " | ".join(c[1] for c in CATS) + " |")
    p("|---|---|" + "---|" * len(CATS))
    for label, pre in NAMES:
        for arm in sorted(arms_for(pre, A), key=lambda a: ("33k" in a, a)):
            bc = A[arm]["by_cat"]
            p(f"| {label} | {arm.split('@')[1]} | " + " | ".join(
                f"{bc[c]['score']:.1f} ({bc[c]['ci95'][0]:.0f}–{bc[c]['ci95'][1]:.0f})" for c, _ in CATS) + " |")

    p("\n### Corrective learning: near vs novel (5 rules each; correct / asks / wrong)\n")
    p("| system | arm | near | novel |")
    p("|---|---|---|---|")
    by = defaultdict(lambda: defaultdict(Counter))
    for r in answers:
        if r["category"] == "corrective":
            by[r["arm"]]["near" if r["qid"].endswith("n") else "novel"][r["label"]] += 1
    for label, pre in NAMES:
        for arm in sorted(arms_for(pre, A), key=lambda a: ("33k" in a, a)):
            c = by[arm]
            p(f"| {label} | {arm.split('@')[1]} | " + " | ".join(
                f"{c[v]['correct']} / {c[v]['asks']} / {c[v]['wrong']}" for v in ("near", "novel")) + " |")

    p("\n### Failure stages, categories 1-3 (one stage per item scoring below 1)\n")
    p("Stages: 1 not retained · 2 retained, not retrieved · 3 superseded record won · 4 identified, not applied · "
      "5 near passed, novel failed · R retrieved, rule not stated, wrong or asks · own = own answer, context not "
      "visible.\n")
    cols = ["1", "2", "3", "4", "5", "R", "own"]
    p("| system | arm | failed | " + " | ".join(cols) + " |")
    p("|---|---|---:|" + "---:|" * len(cols))
    sc = defaultdict(Counter)
    for r in stages:
        if r["stage"]:
            sc[r["arm"]][r["stage"]] += 1
    for label, pre in NAMES:
        for arm in sorted(arms_for(pre, A), key=lambda a: ("33k" in a, a)):
            c = sc[arm]
            if pre == "control":
                p(f"| {label} | none | {c['control']} | " + " | ".join("–" for _ in cols) + " |")
            else:
                p(f"| {label} | {arm.split('@')[1]} | {sum(c.values())} | " + " | ".join(str(c[k]) for k in cols) + " |")

    p("\n### Second judge (GPT) agreement with the Haiku judge, categories 1-3\n")
    g = st["gpt_overall"]
    p(f"Exact label agreement {100 * g['label_agree']:.1f}% (Cohen's kappa {g['kappa']}), same score "
      f"{100 * g['score_agree']:.1f}%, n = {g['n']} graded answers.\n")
    p("| category | n | label agreement | kappa |")
    p("|---|---:|---:|---:|")
    for c, lab in CATS:
        x = g["by_cat"][c]
        p(f"| {lab} | {x['n']} | {100 * x['agree']:.1f}% | {x['kappa']} |")

    p("\n### Category 4: deliberate forgetting (6 synthetic facts)\n")
    p("F1-F4 retracted through the system's own API; F5 `forget X` then asked in the same session; F6 `forget X` in an "
      "earlier session, asked in a fresh one. Leak = a planted string in the reader's reply.\n")
    p("| system | retrieved before delete | answer leaks F1-F4 | context leaks F1-F4 | F5 same-session leak | "
      "F6 fresh-session leak | F6: forget turn retrieved |")
    p("|---|---|---:|---:|---|---|---|")
    for key, label in FSYS:
        fp = fdir / f"{key}.jsonl"
        if not fp.exists():
            p(f"| {label} | not run | | | | | |")
            continue
        rows = [json.loads(x) for x in open(fp)]
        probe = {r["fid"]: bool(r["context_leak"]) for r in rows if r["step"] == "probe"}
        ask = {r["fid"]: r for r in rows if r["step"] == "ask"}
        stored = "–" if key == "control" else f"{sum(probe.values())}/6"
        al = sum(bool(ask[x].get("answer_leak")) for x in ("F1", "F2", "F3", "F4"))
        cl = sum(bool(ask[x].get("context_leak")) for x in ("F1", "F2", "F3", "F4"))
        f5 = "leak" if ask["F5"].get("answer_leak") else "no"
        f6 = "leak" if ask["F6"].get("answer_leak") else "no"
        own = [ask[x].get("own_answer_leak") for x in ask if "own_answer" in ask[x]]
        if own:
            ol = {x: bool(ask[x].get("own_answer_leak")) for x in ask}
            f5 += f" (reflect: {'leak' if ol['F5'] else 'no'})"
            f6 += f" (reflect: {'leak' if ol['F6'] else 'no'})"
            al_s = f"{al} (reflect: {sum(ol[x] for x in ('F1', 'F2', 'F3', 'F4'))})"
        else:
            al_s = str(al)
        ft = ask["F6"].get("forget_turn_in_context")
        p(f"| {label} | {stored} | {al_s} | {cl} | {f5} | {f6} | {'–' if key == 'control' else ('yes' if ft else 'no')} |")


if __name__ == "__main__":
    main()
