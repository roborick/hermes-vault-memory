# Round 6b scripts (markdown vault vs OKF bundle)

Published as run for [report/ROUND6B.md](../../report/ROUND6B.md). Run them from a work directory set in `B6`, with the
round-6 work directory in `R6` (corpus, vault, `r6_read.py`) and `PYTHONPATH` covering this repo and this folder. The
LLM settings (`BAKEOFF_LLM_BASE_URL`, `BAKEOFF_MODEL`) are the same as in round 6.

| step | command | output |
|---|---|---|
| A and B bundles + FTS5 indexes (no LLM) | `python build_ab.py` | `data/A/vault`, `data/B/bundle` |
| C distillation (Haiku) | `python distill.py extract`, then `canon`, `synth` and `write` | `data/{C,D,Clog}/bundle` |
| BM25 contexts | `python capture_ab.py A` (and `B`, `C`, `D`, `Clog`) | `data/ctx/<arm>@pad.jsonl` |
| okf-agent-memory contexts | `python capture_f.py B` (and `D`); needs the `okf` binary in `$B6/bin`, run under `sandbox.sb` | `data/ctx/F-<arm>@pad.jsonl` |
| read + judge at 8k / 33k | `python ../round6/r6_read.py <arm> 2` | `results/r6_answers.jsonl` |
| navigation arm | `python nav.py D 1` (and `B`) | `results/r6_answers.jsonl`, `results/nav_trace.jsonl` |
| stats | `python -I r6b_stats.py` | `results/r6b_stats.json`, `results/r6b_report_tables.md` |

Conformance: `python -I <okf-spec-repo>/skills/okf-generate/scripts/validate.py data/<arm>/bundle`.

Project-area tags (arm B) come from a JSON file of `{"tag": "regex"}` set in `R6B_AREAS`; `areas.example.json` shows the
shape. The run used the user's own project names, which are not published.
