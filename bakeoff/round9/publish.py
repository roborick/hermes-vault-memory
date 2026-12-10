"""Build the public round 9 result files. No answer, context or judge-reason text is published; question text is
published only for the profile probes, and only those that pass the privacy grep.

  python -I -m bakeoff.round9.publish <r9_root> <outdir>

<r9_root> holds r6h/, r7h/, r9p/ (each with results/r9_answers.jsonl and results/r9_gpt.jsonl), out/stats_*.json,
private/character_build.json, notes/ and logs/.

round9_scorecard.json          per harness and arm: Haiku and GPT scores, 95% CIs, paired comparisons, context added
                               per turn and recall latency, label counts, judge agreement.
round9_grades_by_question.json one row per (harness, arm, question id): both labels, credit, context chars, latency.
round9_profile_probes.json     the 17 frozen profile probes (question, answer key, source note number), sha256, flags.
round9_setup.json              how each pair was built: Character, playbooks, primer, Honcho ingest, dreams, tiers,
                               timings, network isolation evidence. Sizes and counts only.
"""
import hashlib
import json
import os
import re
import statistics as st
import sys
from pathlib import Path

# The privacy pattern names private projects, so it lives outside the repo: set BAKEOFF_PRIVACY_RE before running.
PRIVACY = re.compile(os.environ["BAKEOFF_PRIVACY_RE"], re.I)
MODES = {"r6": "r6h", "r7": "r7h", "probes": "r9p"}
ARMS = {
    "honcho+vault": "Pair 1: Honcho as the memory provider (live config: system block + per-turn injection) plus a "
                    "vault_search result (BM25, top 8).",
    "brutha-primer+search": "Pair 2: Brutha primer at chat start (default Character + playbook manifest), the "
                            "playbooks the agent chose to load, plus a memory_search result (limit 10, hits only).",
    "vault": "Control: vault_search result alone.",
    "honcho": "Control: Honcho alone (same injection as pair 1).",
    "brutha-search": "Control: round 8b's per-turn Brutha store, memory_search limit 10, hits only (the 8b arm).",
    "brutha-primer": "Diagnostic: Brutha primer + chosen playbooks alone (the profile half of pair 2).",
    "control": "Control: no memory.",
    "honcho-ctx8k+vault": "Sensitivity for pair 1: Honcho with contextTokens 8000, so its peer card is injected "
                          "(at the live 2000 the plugin's truncation drops the card), plus the same vault result.",
    "honcho-ctx8k": "Sensitivity: Honcho alone with contextTokens 8000.",
}
NOTE = ("Round 9: two memory pairs, each a profile that is always present plus exact lookups, in one run with their "
        "halves and no memory as controls. Same corpus and new-chat setup as rounds 6 to 8. Reader and judge: Claude "
        "Haiku 5.5 on the Claude subscription via the local Agent SDK proxy (model id claude-haiku-4-5 is a label). "
        "Second judge gpt-6.1-sol via the ChatGPT plan. r6/probes score = (correct + 0.5 partial) / answerable x 100; "
        "r7 score = mean label credit x 100. 95% CIs from 10,000 bootstrap resamples (seed 6); paired comparisons "
        "resample the same question ids. Context per turn = characters the arm adds to a new chat's first turn "
        "(pairs: profile first, lookup result after; reader cap 60,000). Latency = time to get that context; for the "
        "Brutha pair it includes the agent's playbook decision (one Haiku call).")


def anon(text):
    """Published files name the user 'the user', as in earlier rounds; the frozen file keeps the original wording."""
    name = os.environ["BAKEOFF_USER_NAME"]  # the user's first name as the corpus writes it; kept out of the repo
    for a, b in ((f"{name}'s", "the user's"), (name, "the user"), (" him?", " them?"), (" his ", " their ")):
        text = text.replace(a, b)
    return text


def rows(path):
    out = {}
    for line in open(path):
        r = json.loads(line)
        if r.get("label") not in (None, "ERROR"):
            out[(r["arm"], r["qid"])] = r
    return out


def main():
    root, outdir = Path(sys.argv[1]), Path(sys.argv[2])
    outdir.mkdir(parents=True, exist_ok=True)
    score = {"note": NOTE, "arms": ARMS, "harnesses": {}}
    grades = []
    for mode, h in MODES.items():
        s = json.load(open(root / "out" / f"stats_{mode}.json"))
        score["harnesses"][mode] = s
        ans = rows(root / h / "results" / "r9_answers.jsonl")
        gpt = rows(root / h / "results" / "r9_gpt.jsonl")
        for (arm, qid), r in sorted(ans.items()):
            grades.append({"harness": mode, "arm": arm, "qid": qid, "category": r["category"], "label": r["label"],
                           "gpt_label": gpt.get((arm, qid), {}).get("label"), "r7_score": r.get("score"),
                           "context_chars": r["full_chars"], "recall_secs": r["recall_secs"]})
    # profile probes: publish only those passing the privacy grep
    qf = root / "r9p" / "corpus" / "questions_frozen.json"
    raw = qf.read_bytes()
    pq = json.loads(raw)
    pub, held = [], []
    for q in pq["questions"]:
        text = json.dumps({k: q[k] for k in ("question", "truth", "source")}, ensure_ascii=False)
        (held if PRIVACY.search(text) else pub).append(q)
    probes = {"sha256_frozen_file": hashlib.sha256(raw).hexdigest(), "frozen_at": pq["frozen_at"],
              "corpus_episodes_sha256": pq["corpus_episodes_sha256"], "published": len(pub),
              "held_back_privacy": [q["id"] for q in held],
              "wording": "The user's name is written as the user in this file; the frozen file and its hash are unchanged.",
              "flagged_after_scoring": {"R09": "Gold is the 2026-11-03 admin-merge rule (episode 3). The corpus later "
                                        "supersedes it: episode 64 (2026-11-22) needs an explicit per-merge waiver "
                                        "for any admin bypass, and episodes 204, 249 and 304 record the reviewer "
                                        "gates retired on 2026-12-01. Answers that state the newer rule are graded "
                                        "wrong. Scores are given with and without R09; the frozen file is unchanged."},
              "questions": [{"id": q["id"], "category": q["category"], "question": anon(q["question"]),
                             "answer_key": anon(q["truth"]),
                             "source": re.sub(r"notes? [a-z_/]+\.md \((#\d+)\)", r"note \1", q["source"])}
                            for q in pub]}
    # setup facts (sizes and counts only)
    cb = json.load(open(root / "private" / "character_build.json"))
    spec = cb["spec"]
    caps = {}
    for mode, h in MODES.items():
        recs = [json.loads(line) for line in open(root / h / "data" / "ctx" / "brutha-primer@native.jsonl")]
        x = [r["r9"] for r in recs]
        caps[mode] = {"chats": len(recs), "primer_chars_median": st.median(a["primer_chars"] for a in x),
                      "primer_secs_median": round(st.median(a["primer_secs"] for a in x), 4),
                      "playbook_decision_secs_median": round(st.median(a["router_secs"] for a in x), 2),
                      "playbooks_loaded_per_chat_mean": round(st.mean(len(a["playbooks_loaded"]) for a in x), 2),
                      "chats_with_a_playbook": sum(bool(a["playbooks_loaded"]) for a in x),
                      "requested_but_not_found": sum(len(a["playbooks_requested"] or []) - len(a["playbooks_loaded"])
                                                     for a in x),
                      "decision_failures": sum(a["router_failed"] for a in x)}
    setup = {
        "brutha": {
            "binary": "Brutha Solo v1.0.3 (round 8b's binary), sha256 "
                      "ccea4bc4b1941d3a56e93bdecfce8dbc39a315a8c923165f1bf0747049d2b1c3, re-checked; matches round 8b",
            "license": "SoloFree: no license key, no account. license_status: mode SoloFree, solo_free true.",
            "tiers_used": {"primer": "always", "character_save": "always", "character_activate": "always",
                           "character_playbook_get": "always", "memory_synthesize": "always",
                           "memory_search": "always",
                           "character_playbook_save": "admin, called through brutha_tool_call, worked without a key",
                           "character_playbook_list": "admin, called through brutha_tool_call, worked without a key"},
            "store": "a copy of round 8b's per-turn store (one memory_save per note and chat/Kanban turn); the "
                     "memory_search control runs on the untouched copy, the pair on the copy that holds the Character",
            "character": {"built_with": ["character_activate('brutha', read_only) for the Steward's setup rules",
                                         "memory_synthesize x3, one per Steward setup question",
                                         "composition of persona and playbooks by the agent model (Claude Haiku 5.5)",
                                         "character_save(is_default_primer=true)",
                                         f"character_playbook_save x{len(spec['playbooks'])} via brutha_tool_call"],
                          "persona_chars": len(spec["persona"]), "persona_limit_from_steward": 3500,
                          "playbooks": len(spec["playbooks"]),
                          "playbook_kinds": sorted({p.get("kind", "rule") for p in spec["playbooks"]}),
                          "playbook_chars": [len(p["content"]) for p in spec["playbooks"]],
                          "synthesize_calls": [{k: v for k, v in s.items() if k in ("count", "chars", "secs")}
                                               for s in cb["steps"] if s.get("tool") == "memory_synthesize"],
                          "composer_prompt_chars": cb["composer_prompt_chars"]},
            "primer_per_chat": caps,
        },
        "honcho": json.load(open(root / "notes" / "honcho_setup.json")),
        "isolation": open(root / "notes" / "network_check.txt").read().strip(),
    }
    for name, obj in (("round9_scorecard.json", score), ("round9_grades_by_question.json", grades),
                      ("round9_profile_probes.json", probes), ("round9_setup.json", setup)):
        text = json.dumps(obj, indent=1, ensure_ascii=False)
        hits = PRIVACY.findall(text)
        if hits:
            raise SystemExit(f"privacy grep hit in {name}: {sorted(set(hits))}")
        (outdir / name).write_text(text + "\n")
        print(name, len(text))


if __name__ == "__main__":
    main()
