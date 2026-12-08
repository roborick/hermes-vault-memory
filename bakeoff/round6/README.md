# Round 6 scripts

These are the scripts behind [report/ROUND6.md](../../report/ROUND6.md). They expect the round-3 to round-5b harness
in `bakeoff/` and a private corpus, so they are here to read, not to run as-is. Environment: `R6` (the round
directory), `REPO` (this checkout), and `HERMES_AGENT_SRC` (a Hermes Agent checkout, needed by `gpt_judge.py` and
`lme_ss_one.py`). `r6_collect.py` also needs `R3_RESULTS`, `R4_RESULTS`, `R5_RESULTS` and `R5B_RESULTS`.

| Script | Item | What it does |
|---|---|---|
| `r6cap.py` | 1, 3 | Wraps any harness adapter and saves the full retrieved context per question, without the harness's 8,000-char cut |
| `r6_baselines_cap.py` | 1, 3 | Vault and ripgrep captures at native depth (top 8) and padded depth (top 40, same ranking) |
| `mb_budgetfit.py` | 1, 3 | MemBukkit: the largest `top_k` whose `memory_search` reply fits each budget |
| `r6_read.py` | 1, 3 | Cuts each capture to 8k / 33k in the order returned, then runs the shared reader and the Haiku judge |
| `r6_item1.py`, `r6_stats.py`, `r6_tables.py` | 1, 2, 3, 5 | Rows, bootstrap CIs, paired bootstrap, McNemar, per-type scores, tables |
| `r6_collect.py` | 2, 5 | Collects every judged answer from rounds 3–5b, applies hand overrides, and tags question types |
| `gpt_judge.py`, `r6_judge2.py` | 4 | GPT second judge (ChatGPT plan via Hermes' `openai-codex` login), agreement, Cohen's κ, rank correlation |
| `lme_run.py`, `lme_ss_one.py` | 6 | LongMemEval-S: per-question stores, retrieval, Haiku reader with the official prompt, official judge prompts, recall@k |
| `r6_digest.py` | 8 | One dated "Daily" digest note per corpus day, in the live nightly format |
| `honcho_latency_ro.py` | 9 | Read-only timing of Honcho's first-turn prefetch reads against the live server |

For publication, project names in `r6_digest.py`'s prompt example and two sample queries in `honcho_latency_ro.py` were
replaced with generic wording, and local paths were replaced with environment variables. Nothing else was changed.
