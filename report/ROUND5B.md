# Round 5b: MemBukkit

> **Model label corrected 2026-12-09.** This report first named the reader and judge `claude-haiku-4-5`. That is the model id the local proxy advertises. The proxy forwards every call to the Claude CLI's `haiku` alias, and the CLI's own cost report for every logged call matches Claude Haiku 5.5 list prices, not Haiku 4.5. The model that answered was Haiku 5.5. Scores are unchanged.

MemBukkit's author asked for this in the round-5 Reddit thread. It was added to the round-5 brief partway through the
run and then missed, so this is a short add-on.

Nothing else changed from [round 5](ROUND5.md):

- **Corpus and questions.** Same corpus and the same 42 frozen questions: 37 answerable, 5 trick.
- **Grading.** Same Haiku reader, judge prompt and harness. Score = (fully right + ½ × partly right) / 37. Treat
  any gap under about 7 points as noise.

The vault control was re-run in the same sandbox, on the same day.


> **Round 6 note.** "About 7 points" was a rule of thumb. Measured by bootstrap, the 95% interval on one score is about ±11 points; paired gaps against the vault are tighter. Every arm's interval and paired test is in [ROUND6.md](ROUND6.md#item-5-real-error-bars).

## Result

MemBukkit did not beat the vault, though one tuned arm tied it.

| Arm | Score | Fully right | Wrong | Stale | Made up | Missed | Trick | 7 changed facts | Reader input tokens / q | Recall p50 / p95 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Vault export + BM25 (control, re-run) | **73.0** | 51.4 | 2 | 0 | 0 | 0 | 5/5 | **85.7** | 14,300 | 2 / 3 ms |
| **(a) `memory_search`, defaults → shared reader** (primary) | **62.2** | 43.2 | 4 | 1 | 0 | 2 | 5/5 | 78.6 | 11,200 | 3.6 / 5.0 s ¹ |
| (b) `memory_search`, `lexical_lane=True` → shared reader | 67.6 | 37.8 | 1 | 0 | 0 | 0 | 5/5 | 71.4 | 14,300 | 3.3 / 4.9 s ¹ |
| (c) `memory_ask`, MemBukkit's own answer (Haiku) | 67.6 | 40.5 | 1 | 0 | 0 | 1 | 5/5 | **85.7** | 8,600 ² | 8.6 / 11.4 s ³ |
| (c) `memory_ask` evidence → shared reader | 41.9 | 29.7 | 4 | 1 | 0 | 12 | 5/5 | 35.7 | 6,500 | 8.6 / 11.4 s ³ |
| *Tuned distiller (`MAX_TURN_CHARS=4000`)*: (a) | 66.2 | 43.2 | 1 | 1 | 0 | 2 | 5/5 | 71.4 | 11,200 | 4.0 / 6.6 s ¹ |
| *Tuned distiller*: (b) `lexical_lane=True` | **73.0** | 51.4 | 2 | 0 | 0 | 0 | 5/5 | 71.4 | 14,300 | 4.3 / 5.0 s ¹ |
| *Tuned distiller*: (c) own answer | 64.9 | 43.2 | 5 | 0 | 0 | 0 | 5/5 | 71.4 | 8,600 ² | 10.8 / 13.2 s ³ |

¹ Wall time of one `memory_search` MCP call. Embedding, ranking and reranking all run on CPU on an M4 Mac that was
busy with other work (load average about 16 on 10 cores). A one-client re-run of arms (a) and (b) on the same store
measured p50 4.5 s and 6.2 s, so these numbers reflect this host under load, not a clean benchmark.
² MemBukkit's own reader call: prompt tokens per question. It also produced about 550 output tokens per answer.
³ Includes MemBukkit's own Haiku answer call, about 3 s p50 at the proxy.

What this shows:

- **Defaults.** On defaults, MemBukkit's retrieval landed in the middle of the field, at 62% against the vault's 73%.
  Turning on the exact-match lane (`lexical_lane=True`, the opt-in BM25 lane its docs describe as helping exact-string queries) helped:
  +5 points on defaults and +7 with the tuned distiller. This corpus is full of PR numbers, task IDs and hostnames.
- **Its own answer is the strong arm.** `memory_ask` scored 68% overall and 6/7 on changed facts, tying the vault on
  changed facts. The same evidence handed to our reader scored 42%, mostly by answering "I don't know" (12 missed).
  MemBukkit's reader prompt walks the dated evidence and tells the model to resolve changed facts to the latest value
  by date. Read 68% against 42% as "the answer step is part of the product", not as a retrieval score.
- **Distiller truncation.** The shipped distiller cuts each turn to 600 chars before extraction. The package's own
  BEAM runs raise this to 4,000, and this corpus's turns are long. Raising it gave 65% more facts (9,671 vs 5,869)
  and helped the search arms by +4 to +5 points. The own-answer arm was flat (65% vs 68%, inside noise).
- **Nothing was made up.** No arm invented an answer, and all 5 trick questions were refused.

### The 7 changed-fact questions

| Arm | C01 | C02 | C03 | C04 | C05 | C06 | C07 | Score |
|---|---|---|---|---|---|---|---|---:|
| Vault (control) | ✔ | ✔ | ✔ | ½ | ✔ | ½ | ✔ | 85.7 |
| (a) `memory_search` | ✔ | stale | ✔ | ½ | ✔ | ✔ | ✔ | 78.6 |
| (b) `lexical_lane=True` | ✔ | wrong | ✔ | ½ | ✔ | ½ | ✔ | 71.4 |
| (c) own answer | ✔ | ✔ | ½ | ½ | ✔ | ✔ | ✔ | 85.7 |
| (c) evidence → shared reader | stale | wrong | ✔ | missed | missed | ½ | ✔ | 35.7 |

MemBukkit tags each hit with `status: current | superseded`. Across all 42 `memory_search` replies, about 6% of the
returned entries were marked superseded: 48 of 830 entries in arm (a). Ingest linked 406 supersessions (645 with the
tuned distiller). In arm (a)'s one stale answer (C02), our generic reader reported a PR's earlier "not ready" status
instead of the later merge. MemBukkit's own reader got C02 right from the same store.

## Ingest, disk and calls

| | Shipped distiller (600 chars/turn) | Tuned (4,000 chars/turn) |
|---|---:|---:|
| `add` sessions (164 notes + 66 chat + 91 Kanban sessions, original dates, oldest first) | 321 | 321 |
| **Distiller LLM calls** (Haiku) | **321** (estimate posted before ingest: 321) | 321 |
| Distiller tokens in / out | 0.65 M / 0.54 M | 0.98 M / 0.84 M |
| Facts stored (atomic + verbatim turn records) | 5,869 (4,573 + 1,296) | 9,671 |
| Supersession links | 406 | 645 |
| Ingest wall time | 434 s distilling (6 parallel) + 252 s sequential `add` | 592 s + 429 s |
| **Store on disk** | **21 MB** (4 MB facts JSONL + 18 MB vectors) | 34 MB |
| Model weights (shared) | 506 MB | |
| Python venv (torch, sentence-transformers) | 987 MB | |

How it was fed:

- **Unit.** One `Memory.add` per session or note, the same call the `memory_add` MCP tool makes. A chat or Kanban
  session went in as its list of user/assistant messages, which MemBukkit treats as one session, so it cost one
  distiller call. Notes went in as a single string. Dates were the original ones.
- **Prewarm.** The distiller calls were first made 6 at a time to fill MemBukkit's own extraction cache. They used the
  same prompt, cache key and mode the `add` path computes. The 321 `add` calls then ran strictly oldest first, so
  supersession saw the real order, and they made 0 more LLM calls.
- **Code.** [`bakeoff/membukkit_ingest.py`](../bakeoff/membukkit_ingest.py) feeds the store,
  [`bakeoff/membukkit_mcp.py`](../bakeoff/membukkit_mcp.py) starts the shipped MCP server, and
  [`bakeoff/adapters/membukkit.py`](../bakeoff/adapters/membukkit.py) asks the questions.

## Scale test: skipped

The round-4/5 scale test adds about 10× filler. MemBukkit's normal ingest path makes one LLM distiller call per
session, so 10× would mean about 3,200 more Haiku calls plus re-embedding. That is not "cheap without LLM calls", the
bar the brief set. There is an `ingest_facts` path that skips the distiller, but it is not how the product stores
memory, so a score from it would not mean much.

## Setup

- **Version.** MemBukkit 0.1.1 from PyPI. Wheel sha256 `9a3ee479…09dea`, checked against the PyPI digest and diffed
  against tag `v0.1.1` = memseekai/membukkit `66a3c822` (Apache-2.0). Extras: `mcp` and `bm25`.
- **LLM wiring.** MemBukkit's own `compat:` OpenAI-compatible backend, `--llm compat:claude-haiku-4-5`, with
  `COMPAT_BASE_URL` pointed at a dedicated local Haiku proxy on a new 127.0.0.1 port and a dummy key. The adapter
  takes a custom base URL with no patching. The distiller and MemBukkit's own reader (`memory_ask`) both used it.
  `OPENAI_API_KEY` was unset, and the Docker image was not used.
- **Retrieval weights.** These were the only downloads. They were fetched once, outside the sandbox, at pinned
  revisions, sha256-checked and placed in the isolated `MEMBUKKIT_HOME`:
  - `MemseekAI/membukkit-biencoder-v1` @ `50ab0a1f`: `model.safetensors` sha256 `92deea14…59f9`, 438 MB.
  - `MemseekAI/membukkit-reranker-v2` @ `0b46ab53`: `model.safetensors` sha256 `038f4495…610e`, 91 MB.
- **Arms.**
  - (a) is the stock `membukkit mcp` server code (`mcp_server.run_mcp`) with the tool's default `top_k=10`. For 41 of
    42 questions the reply held 20 entries: atomic facts plus their verbatim turn records.
  - (b) is the same server with `RetrievalConfig(lexical_lane=True)`, which the CLI has no flag for.
  - (c) calls `memory_ask`. Its answer is graded on its own, as with Hindsight's `reflect` in round 3. The rest of its
    reply, the evidence and receipts, also went to the shared reader.
- **Sandbox.** Every MemBukkit process, both ingest and the MCP servers, ran under `sandbox-exec`:
  - no outbound network except 127.0.0.1;
  - no file writes outside the round's directory;
  - throwaway `HOME` and `MEMBUKKIT_HOME`;
  - `HF_HUB_DISABLE_TELEMETRY=1` and `DO_NOT_TRACK=1`, with Logfire not configured.
- **Network check.** A `log stream` recorder ran for the whole run. It logged **0 network denials** from MemBukkit
  processes during ingest and all asks. A deliberate probe (an HTTPS fetch to huggingface.co, and a file write to the
  real home) was denied, which shows the block was live. MemBukkit made no network calls beyond the local LLM proxy.

### Vault control and a disclosed redo

The vault control was first re-run from an export built from this round's episode file. That export did not match
the round-4/5 vault (titles and paths differed), so the run was discarded and re-run on the round-4/5 export.

The re-run's 42 contexts are byte-identical to round 5's, yet it scored **73.0**, where round 5 scored 78.4.
Round 4's run also scored 73.0. The only change is the reader/judge LLM, run to run, and it moved 10 of 42 labels.
That is the noise floor this report means by "under about 7 points".

## Cost

- **Usage.** 1,495 calls through the round-5b proxy: 6.70 M input tokens and 1.55 M output tokens. This includes
  both MemBukkit ingests, every reader and judge call, the discarded vault run and smoke tests.
- **Spend.** Actual spend $0, on the Claude subscription via a dedicated local proxy on 127.0.0.1, separate from the
  live one. **Errors.** 0.
- **API-list equivalent for MemBukkit ingest** on Haiku 5.5, the model that actually ran: about $0.34 for this corpus
  with the shipped settings ($0.10/M in, $0.50/M out), and about $0.52 with the tuned distiller. The first version
  priced it as Haiku 4.5 ($3.4 and $5.2), ten times higher. `--llm compat:claude-haiku-4-5` below is the proxy's
  model id; the proxy sent every call to Haiku 5.5.

## Sandbox and cleanup

After the run we checked that:

- the proxy, the `log stream` recorder and every MCP or ingest process this run started are gone, and their ports are
  closed;
- the live Hermes config and the live proxy were unchanged, and the Hermes gateway was not restarted;
- `~/.membukkit` was never created;
- the sandbox runtime (venvs, model weights, stores, fake HOME) was deleted.

Private answers, contexts and logs are not published. The grades file has per-question labels only:
[round5b_scorecard.json](round5b_scorecard.json) and
[round5b_grades_by_question.json](round5b_grades_by_question.json).
