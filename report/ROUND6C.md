# Round 6c: Brutha in the equal-context test

> **Model label corrected 2026-12-09.** This report first named the reader and judge `claude-haiku-4-5`. That is the model id the local proxy advertises. The proxy forwards every call to the Claude CLI's `haiku` alias, and the CLI's own cost report for every logged call matches Claude Haiku 5.5 list prices, not Haiku 4.5. The model that answered was Haiku 5.5. Scores are unchanged.

[Round 6](ROUND6.md) left Brutha out and said the reason was that "the email-gated download did not arrive in time".
That was wrong. Brutha's binary had been deleted at the end of round 5. The owner re-fetched the same binary and handed it
over on Dec 8 at 14:30 ET. Round 6 ran until 15:46, but its worker overlooked the handover note. This round runs
Brutha with round 6's item 1 and item 3 method. It also fixes the sentence in ROUND6.md and adds Brutha's rows, marked
⁶ᶜ, to round 6's tables.

## Short version

- **8,000 characters (item 1a): 62.2** (95% CI 50.0–74.3), against the vault's 67.6. Δ −5.4 (−17.6 to +6.8), p 0.43.
  That ties MemBukkit's budget-fit arm, just behind Holographic's tool and `session_search` (63.5).
- **33,000 characters (item 1b): 67.6** (56.8–77.0), against the vault's 77.0. Δ −9.5 (−20.3 to +1.4), p 0.10.
  That is just behind `session_search` and Uteke (68.9).
- **20 new questions at its own depth (item 3a): 47.2**, level with the vault's 47.2. It scores 35 on the paraphrase
  questions (vault 30) and 62.5 on "true now" (vault 68.8).
- **No result is significantly different from the vault.** Every paired interval crosses zero, and the GPT second
  judge keeps the same picture: 71.6 / 78.4 / 44.4, against the vault's 81.1 / 89.2 / 55.6.
- **One caveat specific to Brutha.** Its ranking depends on `limit`. Round 6's rule cuts the deep (padded) reply to
  8k. Cutting Brutha's default reply to 8k instead gives 60.8, a difference well within the noise.

## What was run

- **System.** Brutha Solo v1.0.2, the free tier, through MCP stdio only. The binary was copied from the re-fetched
  download (sha256 `1c098299…316e`, the same binary as round 5) and ad-hoc re-signed, as round 5 did. Neither the
  vendor `install.sh` nor `brutha-mcp install` was run.
- **Arm.** Round 5's best Brutha arm, `brutha-docs+tool+hits` (71.6 in round 5):
  - The 321 vault markdown files go in through one `import_docs` call. That gave 2,296 sections, the same count as
    round 5, in 105 s.
  - Questions are asked with `memory_search` (`snippet: false`).
  - The JSON reply is trimmed to the ranked `results`, keeping each hit's date and text and dropping `linked_context`
    and metadata. This is the "hits only" arm from round 5.
- **Sandbox.** Round 5's `sandbox-exec` profile: no outbound network except localhost, and no file writes outside the
  round directory. HOME was a throwaway directory outside `~/.hermes`. The same profile was tested on its own: `curl`
  to an outside IP was blocked, loopback was allowed, and a write into `~/.hermes` was refused. `log stream` recorded
  no denials for `brutha-mcp` during this round. Round 5 recorded two DNS attempts.
- **Embedder.** Round 5 pinned `Xenova/bge-small-en-v1.5` at commit `ea104dac`, with `model.onnx` sha256
  `828e1496…`, which equals the Hugging Face LFS etag. Round 5's copy was removed at its cleanup, so the harness
  fetched the same commit again. The sha256 matched, and the files were seeded into the sandbox HOME. `HF_ENDPOINT`
  pointed at a loopback logger, which saw zero requests from Brutha.
- **Startup.** As in round 5, we created `~/.brutha/index` in the sandbox HOME and waited for the index to be ready
  before asking anything. The first search after each start still took 103–108 s, and it was not scored.

## Method: round 6's items 1 and 3, unchanged

- **Captures.** Every question was asked twice, and the full reply was saved each time:
  - **Default depth, `limit` 10** (round 5's setting). The hits-only reply was 6.7k–104k characters, median 40.6k.
  - **Padded, `limit` 50.** This is "ask for more with the system's own depth setting". The reply was 134k–422k
    characters, so every question reached 33,000.
- **Arms**, using round 6's `r6_read.py` unchanged:
  - `@8k`: the padded reply cut to its first 8,000 characters.
  - `@33k`: the padded reply cut to its first 33,000 characters.
  - `@native`: the default-depth reply uncut, for the 20 new questions. The reader still caps context at 60,000
    characters, as it does for every system.
- **Questions.** The 42 original questions and round 6's 20 frozen new ones, whose hash was pushed before any system
  saw them.
- **Reader and judge.** Claude Haiku 5.5 with the same prompts, on a Claude subscription through a dedicated proxy at
  127.0.0.1:8894. That is not the live 8898, round 6's 8892, or round 6b's 8893.
- **Statistics.** Round 6's `r6_stats.py`: 10,000 bootstrap resamples of questions (seed 6), a paired bootstrap and an
  exact McNemar test against the vault, and per-type columns.
  - The vault side is round 6's own vault rows: the same answers and labels as published.
  - The vault scores reproduce exactly under both judges: 67.6 / 77.0 / 47.2 (Haiku) and 81.1 / 89.2 / 55.6 (GPT).
  - The bootstrap was run over the Brutha and vault rows only, so the published intervals of the other systems are
    unchanged.
- **Second judge.** `gpt-6.1-sol` on the ChatGPT plan, through Hermes' `openai-codex` login, with round 6's
  `gpt_judge.py` and the same (question, answer) dedupe key. 179 new answers were graded. 68 rows had an answer
  identical to one round 6 already graded, and that label was reused.

## Results

### 42 original questions

| Arm | Score | 95% CI | Δ vs vault (95% CI) | p (paired bootstrap) | McNemar p | Exact IDs (13) | Decisions (9) | People (8) | Changed (7) | Trick | Context chars p50 | 2nd judge (GPT) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **1a: 8,000 chars** (padded reply cut, round 6's rule) | **62.2** | 50.0–74.3 | -5.4 (-17.6 to +6.8) | 0.428 | 1.000 | 69.2 | 83.3 | 43.8 | 42.9 | 4/5 | 8,000 | 71.6 |
| 8,000 chars, default (`limit` 10) reply cut ² | **60.8** | 48.6–73.0 | -6.8 (-20.3 to +6.8) | 0.355 | 0.790 | 50.0 | 77.8 | 62.5 | 57.1 | 5/5 | 8,000 | 70.3 |
| **1b: 33,000 chars** | **67.6** | 56.8–77.0 | -9.5 (-20.3 to +1.4) | 0.100 | 0.109 | 73.1 | 72.2 | 62.5 | 57.1 | 5/5 | 33,000 | 78.4 |
| Default depth, uncut (round-5 reproduction) ³ | **66.2** | 55.4–75.7 | -12.2 (-24.3 to +0.0) | 0.067 | 0.109 | 61.5 | 88.9 | 56.2 | 57.1 | 5/5 | 36,646 | 82.4 |

The 8k arm made up an answer to one trick question (A05). It stated a "latest recommendation" for a decision that is
not in the corpus. All the other Brutha arms refused all five trick questions.

### The 20 new questions

| Arm | Score | 95% CI | Δ vs vault (95% CI) | p (paired bootstrap) | McNemar p | Paraphrase (10) | True now (8) | Trick | Context chars p50 | 2nd judge (GPT) |
|---|---|---|---|---|---|---|---|---|---|---|
| **3a: own default depth** (`limit` 10) | **47.2** | 25.0–66.7 | +0.0 (-19.4 to +19.4) | 1.000 | 1.000 | 35.0 | 62.5 | 2/2 | 53,513 | 44.4 |
| 3b: 8,000 chars | **33.3** | 16.7–50.0 | +2.8 (-13.9 to +16.7) | 0.844 | 1.000 | 30.0 | 37.5 | 2/2 | 8,000 | 33.3 |
| 8,000 chars, default reply cut ² | **30.6** | 13.9–50.0 | +0.0 (-16.7 to +13.9) | 1.000 | 1.000 | 25.0 | 37.5 | 2/2 | 8,000 | 27.8 |
| 3c: 33,000 chars | **47.2** | 25.0–69.4 | -5.6 (-25.0 to +13.9) | 0.660 | 1.000 | 40.0 | 56.2 | 2/2 | 33,000 | 38.9 |

Item 3d (the system's own answer) does not apply. Round 5 tested Brutha only through `memory_search` and the shared
reader. Its `memory_synthesize` tool was not evaluated in round 5 or here.

² **Brutha's ranking changes with `limit`.** Asking for 50 hits does not give the default 10 hits plus 40 more. The
top 10 at `limit` 50 match the top 10 at `limit` 10 for only 4 of the 62 questions, and on average 7.5 of the 10 are
shared. Round 6's rule cuts the padded reply, and that row is the one in ROUND6.md. Cutting the default reply instead
is the other reasonable reading for this system. It gives 60.8 and 30.6, which are within a question or two of the
main rows.

³ **Round-5 reproduction.** This is round 5's arm as round 5 ran it: the default reply, uncut except for the reader's
60,000 cap. Round 5 scored it 71.6, and this rebuild scores 66.2. Its Δ is paired against round 5's vault labels
(78.4), because round 6 did not re-run the vault at default depth on the 42 questions. The store was rebuilt from the
same files with the same binary and embedder, and gave the same 2,296 sections. Retrieval is not bit-identical,
though: the top hit is the same as round 5's for 32 of 42 questions. Reader sampling adds its own noise. The 5.4-point
drop is 4 questions' worth of correct answers, well inside the ±10-point interval.

## What it shows

Brutha belongs in the same group as the other systems that tie the vault once budgets are equal: Holographic's
`fact_store` tool, `session_search`, MemBukkit's budget-fit arm, Uteke and agentsview. It is a little behind the
vault at both budgets, like every other system, and the gap is not significant. On the 20 new questions it ties the
vault at its own depth, and it does slightly better on paraphrased questions (35 vs 30), which is the vault's known
weak spot. Its exact-identifier score at 33k (73.1) is above the vault's (69.2), but its changed-fact score (57.1)
is well below the vault's (85.7).

## Not done, with reasons

- **LongMemEval (round 6 item 6).** Not run for Brutha here. Each LongMemEval question needs its own fresh store
  (about 48 sessions). For Brutha that means 500 separate imports and server starts, and each start's first search
  took about 100 s in this sandbox. That is many hours of a CPU-bound closed binary, so it was kept out of this
  focused fix.
- **Round-6 rankings and judge-agreement numbers** (items 2, 4 and 5) were not recomputed with Brutha. Items 2 and 5
  cover rounds 3–5b, where Brutha is already included. Item 4's agreement figures are unchanged, and Brutha's GPT
  scores are in the tables above.

## Cost

- **Haiku (Claude subscription, dedicated proxy 127.0.0.1:8894):** 502 calls (249 reader, 253 judge), with 0 proxy
  errors. One judge call returned unparseable output, and that answer was re-read and re-judged, as round 6 did. The
  API-list equivalent is $0.58. Actual spend: $0.
- **GPT second judge (ChatGPT plan):** 179 calls, 60k input and 10k output tokens. Actual spend: $0.
- **No LLM was used to store memories.** Brutha's ingest is local embedding only.

## Sandbox and cleanup

- Everything ran under one throwaway round directory on an external drive. The live vault, Honcho, memory config,
  Hermes gateway and the live proxy on 8898 were not touched.
- After the run, every process this round started was stopped: the proxy, the loopback HF logger, the `log stream`
  recorder and every `brutha-mcp`. A listener and process check confirmed it.
- The re-fetched download in `bakeoff-r6-dl` was left in place. The round directory's Brutha runtime (store, copied
  binary and model) was archived, not deleted.

## Reproducing

The scripts are in [`bakeoff/round6c/`](../bakeoff/round6c/). They are round 5's Brutha wrapper and seed script,
adapted to this round's directory, plus `r6c_extra.py` for the two supplementary arms. Everything else is round 6's
scripts, unchanged. The statistics are in [`round6c_scorecard.json`](round6c_scorecard.json), and both judges' labels
for every Brutha answer are in [`round6c_grades_by_question.json`](round6c_grades_by_question.json).
