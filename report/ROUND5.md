# Round 5: Holographic, Uteke and Brutha Solo

Requested in the round-4 Reddit thread. This round adds three local memory systems:

- **Holographic**, the provider that used to ship inside Hermes.
- **Uteke**, a single Rust binary that combines vector and full-text search.
- **Brutha Solo**, a closed-source local memory server, free tier.

Nothing else changed from [round 3](ROUND3.md) and [round 4](ROUND4.md):

- **Corpus and questions.** Same corpus and the same 42 frozen questions: 37 answerable, 5 trick.
- **Grading.** Same Haiku reader, judge prompt and replay harness. Every chat was fed in turn by turn, oldest first.
- **Score.** Score = (fully right + ½ × partly right) / 37. Treat any gap under about 7 points as noise.

We re-ran the vault and ripgrep controls in this round's sandbox:

| Control | Round 3 | Round 4 | Round 5 |
|---|---:|---:|---:|
| Vault | 78.4 | 73.0 | 78.4 |
| ripgrep | 67.6 | 70.3 | 66.2 |

Nothing changed between rounds 4 and 5, yet the vault moved 5.4 points. Gaps of that size are run-to-run noise.

**Short version:**

- **Nothing beat the plain vault (78.4).**
- **Brutha was the strongest new system, but only after we trimmed its reply.**
  - With its search results passed to the reader directly, it scored 71.6 on the imported vault markdown and 68.9 fed
    turn by turn. Both are within noise of the vault.
  - With its raw reply, the turn-by-turn store scored 10.8. That reply averages 139,000 characters. Most of it is
    linked context and metadata, placed before the actual hits, so the reader's 60,000-character cap cut the hits off.
  - Steady-state search is fast (28–31 ms), but starting it is slow. The first search after a start took 112 to
    207 s. Without a saved index snapshot, every start re-embeds the whole store.
- **Holographic stores almost nothing from a replay on defaults.**
  - Defaults: 0 facts, score 0.0.
  - `auto_extract`: 3 facts. `mirror_memory_writes`: 2 facts. These scored 1.4 auto and 2.7 with the tool.
  - Mirroring kept only 2 of the 164 notes because it refuses anything over 1,000 characters. The median note is
    2,447 characters.
  - We also built an upper bound that is not the real hook path: every turn written through `fact_store add` in
    pieces of up to 950 characters. With its `fact_store` search tool it scored 64.9, with or without
    nomic-embed-text embeddings. Auto-recall alone scored 40.5 to 47.3.
- **Uteke scored 59.5 when each turn was stored with `uteke_remember`.**
  - It did well on the changed-fact questions: 78.6, with no stale answers.
  - Its shipped Hermes plugin injects 5 hits of 200 characters each and scored 18.9.
  - Its documented capture-and-extract path scored 35.1. Extraction ran offline: it uses rules, not an LLM.
  - Its document import scored 17.6 through `uteke_recall`, which returns section titles and 200-character snippets.
    Fetching the top 5 documents with `uteke_doc_get` raised that to 54.1.
  - **It fell apart at 10× scale: 59.5 → 24.3.** At 10×, 74% of its hits were filler. The full ~54× test was not
    run; the projected import time is 6 hours or more.
- **None of the three resolved a changed fact on its own.**
  - Holographic's `fact_store contradict` listed 40 candidate pairs. Six of them touch one of our 7 changed facts.
  - Uteke's contradiction ledger stayed empty.
  - Brutha logged 4,409 comparisons it labelled "contradicted" in its local telemetry table, but superseded nothing.


> **Round 6 note.** "About 7 points" was a rule of thumb. Measured by bootstrap, the 95% interval on one score is about ±11 points; paired gaps against the vault are tighter. Every arm's interval and paired test is in [ROUND6.md](ROUND6.md#item-5-real-error-bars).

## Changed facts, disk and speed

The 7 changed-fact questions ask for a value that the corpus later superseded. "Stale" means the reader gave the old
value. The table lists the best arm of each system plus the controls.

| Arm | All 37 | 7 changed facts | Stale answers | Store on disk | Ingest time | Recall p50 / p95 |
|---|---:|---:|---:|---|---|---|
| Vault BM25 (control) | 78.4 | 92.9 | 0 | (round 4: 1.5 MB notes) | seconds | 3 / 7 ms |
| ripgrep (control) | 66.2 | 78.6 | 1 | (round 4: 1.5 MB notes) | seconds | 0.24 / 0.34 s |
| Brutha `import_docs`, hits only | 71.6 | 57.1 | 1 | 17 MB + 128 MB model | 201 s (321 files → 2,296 sections) | 28 ms / 28.6 s ¹ |
| Brutha per turn, hits only | 68.9 | 71.4 | 0 | 17 MB + 128 MB model | 184 s (978 saves) | 31 / 62 ms ¹ |
| Holographic upper bound + tool | 64.9 | 64.3 | 0 | 17 MB | 183 s (2,352 `fact_store add` calls) | 0.10 / 0.18 s |
| Holographic upper bound + embeddings + tool | 64.9 | 50.0 | 1 | 26 MB | 183 s + 61 s vector catch-up | 0.22 / 0.65 s |
| Uteke `uteke_remember` per turn + recall | 59.5 | 78.6 | 0 | 16 MB + 217 MB model | 603 s (978 calls) ² | 94 ms / 0.22 s |
| Uteke doc import, recall + `doc_get` | 54.1 | 42.9 | 2 | 30 MB + 217 MB model | 586 s (321 files) ² | 6 / 28 ms |
| Uteke capture + offline extract + recall | 35.1 | 21.4 | 1 | 42 MB + 217 MB model | 82 s + 119 s extract | 88 ms / 0.12 s |

¹ Steady state only. The first search after a start took 112–207 s, shown separately in the Brutha notes below. The
docs arm's p95 comes from the first few questions after a start, which took 8–35 s each.
² Uteke's ingests ran next to other arms on a busy machine, so its ingest times are pessimistic. Recall times were
measured with nothing else running.

**Contradiction handling.** Each system's own mechanism, checked after the replay:

- **Holographic** has a `fact_store` `contradict` action. It listed 40 candidate pairs (41 with embeddings).
  - Six pairs touch one of our 7 changed facts: the app version that moved from 1.0.5 to 1.0.6.
  - Nothing is resolved automatically. The agent has to act on the list.
- **Uteke** has a supersession ledger. `uteke contradictions list` is empty for every arm, so nothing was superseded.
- **Brutha** logged 9,714 comparisons between each new memory and older candidates in its local `resolution_telemetry`
  table.
  - It labelled 4,409 of them "contradicted".
  - Zero memories ended up `superseded_by` or archived.

## Scale test

Same filler and method as [round 4](ROUND4.md#scale-test). Uteke got the x10 filler (37,790 JSONL rows from 18,930
filler sessions) through `uteke import`, on top of a copy of its 1× per-turn store. The vault, ripgrep and agentsview
numbers are round 4's.

| System | Score 1× / x10 / ~54× | Changed facts 1× / x10 | Recall p50 1× / x10 | Build at x10 |
|---|---|---|---|---|
| Vault BM25 (round 4) | 73.0 / 66.2 / 73.0 | 92.9 / 78.6 | 2 / 9 ms | seconds |
| ripgrep (round 4) | 70.3 / 62.2 / 68.9 | 85.7 / — | 0.19 / 1.64 s | seconds |
| agentsview FTS (round 4) | 66.2 / 70.3 / 64.9 | — | 0.33 / 0.59 s | minutes |
| **Uteke `uteke_recall`** | **59.5 / 24.3 / not run** | **78.6 / 7.1** | **94 / 37 ms** | **3,633 s import (33,015 rows in, 4,775 duplicates skipped); 528 MB store** |

- **Uteke was buried.** At x10 it fell 35 points, far outside noise. The top 10 still came back, but 269 of the 364
  hits across the 42 questions were filler. Real memories were outranked by short, keyword-dense fake ops chatter.
- **Recall got faster** because the filler hits are short: mean context fell from 20,251 to 6,978 characters.
- **~54× not run: index time does not allow it.** The full filler is 220,852 rows. x10 took 61 minutes, and the
  import slowed as the store grew. A straight-line projection is about 6 hours, and our earlier probe under load
  projected 19. The card made this test conditional on index time, and with a 35-point drop already at x10, a full
  run would not change the conclusion.
- **Holographic and Brutha were not scale-tested.** The card asked for Uteke only.

## Results

Combined table, as a percentage of the 37 answerable questions, sorted by score. Round-5 rows are in bold. Round-3 and
round-4 rows are copied from [ROUND4.md](ROUND4.md). Round-5 rows come from
[round5_scorecard.json](round5_scorecard.json), with per-question labels in
[round5_grades_by_question.json](round5_grades_by_question.json).

- **"auto"** is what the system injects on its own before the model answers (prefetch or auto-recall).
- **"+ tool"** or a named search tool means that tool was called once with the question.
- **Wrong** counts wrong and stale answers. **Made up** counts confident answers with no basis. **Trick** is the 5
  questions whose answer is not in the corpus.
- **Recall p50** is the time to fetch memory, not to answer.

| System | Round | Score | Fully right | Wrong | Made up | Missed | Trick | Recall p50 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **Vault-memory export + BM25 (control, re-run)** | 5 | 78.4 | 59.5 | 0 | 1 | 0 | 5/5 | 3 ms |
| Vault-memory export + BM25 (round-1 vault arm) | 3 | 78.4 | 56.8 | 0 | 0 | 0 | 5/5 | 3 ms |
| Vault-memory export + BM25 (control, re-run) | 4 | 73.0 | 51.4 | 1 | 1 | 0 | 5/5 | 2 ms |
| Hindsight reflect (own answer) | 3 | 73.0 | 51.4 | 2 | 0 | 0 | 5/5 | 43.43 s |
| **Brutha `import_docs` + `memory_search`, hits only** | 5 | 71.6 | 51.4 | 3 | 0 | 0 | 5/5 | 28 ms |
| Hermes session_search, limit 8, full sessions | 3 | 71.6 | 54.1 | 2 | 0 | 2 | 5/5 | 32 ms |
| Plain markdown + ripgrep (control, re-run) | 4 | 70.3 | 54.1 | 1 | 0 | 4 | 5/5 | 0.19 s |
| graphify graph + vault BM25 | 4 | 70.3 | 45.9 | 2 | 0 | 0 | 5/5 | 0.15 s |
| **Brutha per turn + `memory_search`, hits only** | 5 | 68.9 | 45.9 | 1 | 0 | 2 | 5/5 | 31 ms |
| vault-memory plugin `vault_search` (defaults) | 3 | 68.9 | 48.6 | 3 | 0 | 1 | 5/5 | 5 ms |
| Plain .md log + ripgrep | 3 | 67.6 | 45.9 | 0 | 0 | 4 | 5/5 | 0.17 s |
| **Plain markdown + ripgrep (control, re-run)** | 5 | 66.2 | 48.6 | 3 | 0 | 3 | 5/5 | 0.24 s |
| agentsview v0.50.0 MCP search, FTS | 4 | 66.2 | 45.9 | 1 | 0 | 4 | 5/5 | 0.33 s |
| agentsview v0.50.0 MCP search, hybrid (local embeddings) | 4 | 66.2 | 45.9 | 3 | 0 | 2 | 5/5 | 0.36 s |
| Hermes session_search, defaults | 3 | 66.2 | 45.9 | 0 | 0 | 5 | 5/5 | 14 ms |
| **Holographic, every turn via `fact_store add` (upper bound) + tool** | 5 | 64.9 | 40.5 | 4 | 0 | 0 | 5/5 | 0.10 s |
| **Holographic upper bound + nomic-embed-text + tool** | 5 | 64.9 | 37.8 | 2 | 0 | 1 | 5/5 | 0.22 s |
| **Brutha `import_docs` + `memory_search` (raw reply)** | 5 | 63.5 | 43.2 | 5 | 0 | 1 | 5/5 | 28 ms |
| **Uteke v0.24.2 `uteke_remember` per turn + `uteke_recall`** | 5 | 59.5 | 45.9 | 5 | 0 | 5 | 5/5 | 94 ms |
| Hindsight auto-recall + `hindsight_recall` tool | 3 | 58.1 | 37.8 | 3 | 0 | 4 | 5/5 | 6.54 s |
| Memanto own answer | 3 | 58.1 | 43.2 | 4 | 0 | 6 | 5/5 | 4.06 s |
| Hindsight auto-recall, `recall_sync: true` | 3 | 55.4 | 27.0 | 2 | 0 | 4 | 5/5 | 3.52 s |
| **Uteke doc import, recall + `uteke_doc_get` top 5** | 5 | 54.1 | 37.8 | 3 | 0 | 8 | 5/5 | 6 ms |
| agentmemory auto-recall + memory tools | 4 | 52.7 | 32.4 | 5 | 0 | 5 | 5/5 | 50 ms |
| Mnemoteca (agent decides what to save) | 3 | 52.7 | 29.7 | 2 | 0 | 7 | 5/5 | 0.73 s |
| OpenViking auto-recall + `viking_search` | 3 | 52.7 | 35.1 | 2 | 0 | 9 | 5/5 | 0.54 s |
| Mnemosyne tuned + tool | 3 | 51.4 | 29.7 | 2 | 0 | 7 | 5/5 | 0.11 s |
| **Holographic upper bound + nomic-embed-text, auto** | 5 | 47.3 | 27.0 | 2 | 0 | 10 | 5/5 | 0.19 s |
| OpenViking tuned + tool | 4 | 47.3 | 27.0 | 8 | 0 | 4 | 5/5 | 3.33 s |
| Honcho auto-recall + `honcho_search` | 3 | 47.3 | 24.3 | 2 | 0 | 9 | 5/5 | 2.23 s |
| agentmemory /search + memory tools | 4 | 45.9 | 24.3 | 3 | 0 | 9 | 5/5 | 55 ms |
| agentmemory 0.9.33 auto-recall (/recall) | 4 | 45.9 | 27.0 | 4 | 0 | 9 | 5/5 | 30 ms |
| Memanto auto-recall | 3 | 45.9 | 32.4 | 4 | 1 | 9 | 5/5 | 69 ms |
| Memanto auto-recall + tool | 3 | 45.9 | 27.0 | 3 | 0 | 10 | 5/5 | 0.14 s |
| OpenViking default + tool | 4 | 44.6 | 27.0 | 5 | 1 | 8 | 5/5 | 0.51 s |
| YantrikDB recall tool (engine 0.26.0) | 4 | 43.2 | 21.6 | 5 | 0 | 8 | 5/5 | 29 ms |
| **Holographic, every turn via `fact_store add` (upper bound), auto** | 5 | 40.5 | 21.6 | 3 | 0 | 12 | 5/5 | 92 ms |
| YantrikDB recall tool (engine 0.23.6) | 4 | 40.5 | 18.9 | 4 | 0 | 10 | 5/5 | 26 ms |
| agentmemory /search | 4 | 40.5 | 21.6 | 7 | 0 | 8 | 5/5 | 29 ms |
| Mem0 auto-recall + `mem0_search` | 3 | 39.2 | 18.9 | 3 | 0 | 12 | 5/5 | 0.15 s |
| OpenViking tuned (Qwen3 embed + rerank, intent model) | 4 | 37.8 | 21.6 | 8 | 0 | 9 | 5/5 | 3.23 s |
| Mem0 auto-recall | 3 | 36.5 | 13.5 | 4 | 0 | 11 | 5/5 | 67 ms |
| Mnemosyne tuned, auto-recall | 3 | 36.5 | 27.0 | 3 | 0 | 17 | 5/5 | 73 ms |
| **Uteke `uteke_capture` + offline extract + `uteke_recall`** | 5 | 35.1 | 24.3 | 3 | 0 | 17 | 5/5 | 88 ms |
| OpenViking default (re-run) | 4 | 28.4 | 16.2 | 4 | 1 | 17 | 5/5 | 0.31 s |
| claude-mem MCP search tools | 4 | 28.4 | 18.9 | 4 | 0 | 19 | 5/5 | 0.13 s |
| Hermes session_search, real install (Kanban hidden) | 3 | 27.0 | 13.5 | 8 | 0 | 14 | 5/5 | 14 ms |
| claude-mem session-start block + prefetch | 4 | 25.7 | 18.9 | 4 | 0 | 21 | 5/5 | 0.20 s |
| Honcho dialectic (`honcho_chat`, own answer) | 3 | 25.7 | 13.5 | 9 | 0 | 13 | 5/5 | 5.74 s |
| OpenViking auto-recall | 3 | 25.7 | 16.2 | 4 | 0 | 19 | 5/5 | 0.25 s |
| claude-mem v17.3.0 prefetch | 4 | 24.3 | 13.5 | 4 | 0 | 20 | 5/5 | 0.18 s |
| **Uteke per turn, shipped Hermes plugin auto-recall** | 5 | 18.9 | 5.4 | 3 | 0 | 22 | 5/5 | 59 ms |
| ByteRover auto-recall + `brv_query` | 3 | 18.9 | 13.5 | 1 | 0 | 26 | 5/5 | 2.50 s |
| **Uteke capture + extract, plugin auto-recall** | 5 | 17.6 | 8.1 | 2 | 0 | 25 | 5/5 | 78 ms |
| **Uteke doc import + `uteke_recall type=doc`** | 5 | 17.6 | 8.1 | 6 | 0 | 21 | 5/5 | 16 ms |
| Limbic auto-recall + tool | 3 | 17.6 | 13.5 | 2 | 0 | 26 | 5/5 | 0.78 s |
| Limbic auto-recall | 3 | 14.9 | 8.1 | 3 | 0 | 25 | 5/5 | 0.77 s |
| graphify v0.9.128 graph only | 4 | 12.2 | 0.0 | 0 | 0 | 28 | 5/5 | 0.15 s |
| **Brutha Solo v1.0.2 `memory_save` per turn + `memory_search` (raw reply)** | 5 | 10.8 | 2.7 | 3 | 0 | 27 | 5/5 | 32 ms |
| Hindsight auto-recall (defaults) | 3 | 10.8 | 5.4 | 0 | 0 | 31 | 5/5 | 3.12 s |
| ByteRover auto-recall | 3 | 6.8 | 2.7 | 3 | 0 | 30 | 5/5 | 1.28 s |
| **Holographic `auto_extract` + tool** | 5 | 2.7 | 2.7 | 0 | 0 | 36 | 5/5 | 5 ms |
| **Holographic `mirror_memory_writes` + tool** | 5 | 2.7 | 2.7 | 0 | 0 | 36 | 5/5 | 5 ms |
| **Holographic `auto_extract`, auto** | 5 | 1.4 | 0.0 | 0 | 0 | 36 | 5/5 | 3 ms |
| **Holographic `mirror_memory_writes`, auto** | 5 | 1.4 | 0.0 | 0 | 0 | 36 | 5/5 | 3 ms |
| **Holographic v0.33.4 defaults, auto** | 5 | 0.0 | 0.0 | 0 | 0 | 37 | 5/5 | 2 ms |
| **Holographic defaults + `fact_store` search** | 5 | 0.0 | 0.0 | 0 | 0 | 37 | 5/5 | 3 ms |
| **Uteke doc import, plugin auto-recall** | 5 | 0.0 | 0.0 | 0 | 0 | 37 | 5/5 | 71 ms |
| YantrikDB auto-recall (engine 0.26.0) | 4 | 0.0 | 0.0 | 0 | 0 | 37 | 5/5 | — |
| YantrikDB plugin v0.28.0 auto-recall (engine 0.23.6) | 4 | 0.0 | 0.0 | 0 | 0 | 37 | 5/5 | — |
| Honcho auto-recall (defaults) | 3 | 0.0 | 0.0 | 1 | 0 | 36 | 5/5 | 2.11 s |
| Mnemosyne default | 3 | 0.0 | 0.0 | 1 | 0 | 36 | 5/5 | 30 ms |
| Mnemosyne default + tool | 3 | 0.0 | 0.0 | 1 | 0 | 36 | 5/5 | 40 ms |
| No memory | 3 | 0.0 | 0.0 | 1 | 0 | 36 | 5/5 | — |
| Hindsight on local models (Gemma 3 12B / Gemma 4 E2B) | 4 | could not run | | | | | | |

## System notes and caveats

### Holographic v0.33.4 (itpartypattaya/hermes-plugin-holographic @ 20ec58ee)

- **Version.** We tested the version the card pinned, 0.33.4. Hermes's plugin catalog has since moved to 0.37.0,
  which we did not test.
- **Setup.** Local SQLite with FTS5, trust scores and HRR recall, loaded as a Hermes memory provider in an isolated
  HERMES_HOME. The replay drove its real hooks: 321 sessions, 814 turns, 164 memory writes.
- **Defaults store nothing.** With `auto_extract` off, facts are only stored when the agent calls `fact_store`, and a
  replay has no agent making those calls. The hooks stored 0 facts.
- **`auto_extract` stored 3 facts** from 814 turns. Its rule-based extractor looks for first-person preference and
  decision phrasing, and our ops chatter rarely matches it.
- **`mirror_memory_writes` stored 2 of the 164 notes.** The other 162 were refused as "too long for a fact (N
  characters; at most 1000)". Note lengths run from 816 to 5,744 characters, with a median of 2,447.
- **Upper bound (not the real hook path).** We wrote every note and turn through `fact_store add`, split into pieces
  of up to 950 characters:
  - 2,306 stored and 46 refused; the store ended with 2,277 facts.
  - Searching with its `fact_store` tool scored 64.9. Auto-recall (prefetch) scored 40.5.
  - This shows what the store can do once facts are in it. It is not what Hermes gets from a normal conversation
    unless the agent saves facts on its own.
- **Embeddings (Ollama `nomic-embed-text` at 127.0.0.1:11434).** Cheap to run.
  - Vectors fill lazily, at most 32 facts per turn, so after the replay none existed. Running its own catch-up for
    61 s embedded all 2,277.
  - Prefetch improved from 40.5 to 47.3, which is within noise. The tool arm was unchanged at 64.9.
- **No network or model calls** on defaults, as documented.

### Uteke v0.24.2 (codecoradev/uteke)

- **Install.** We used the `aarch64-apple-darwin` release tarball. Its sha256 matched `checksums-sha256.txt`; the
  cosign signature was not verified because cosign isn't installed here. We did not use `curl | sh`, and did not run
  `uteke init --agent hermes`, `connect` or `onboard`.
- **Settings.** `UTEKE_NO_UPDATE_CHECK=1`, with the data dir in the sandbox.
- **Model download.** EmbeddingGemma q4 (217 MB) was downloaded once from Hugging Face on the first run, as documented.
  After that it ran offline under the sandbox.
- **Connection.** Over MCP (`uteke-mcp`), per its Hermes integration doc.
  - Its Hermes memory-provider mode was removed upstream.
  - The shipped Hermes plugin is recall-only: it auto-recalls through `pre_llm_call`, injecting 5 hits of 200
    characters each. Writes have to come from the agent or an MCP client, so our replay wrote through MCP.
  - We scored the plugin, loaded unchanged, as the "auto-recall" arms.
- **One store per arm.** `uteke-mcp` has no `--store` flag, and our first run put every arm into one shared store.
  We wiped it and gave each arm its own `UTEKE_HOME`.
- **Arms:**
  - **`uteke_remember` per turn: 59.5.** 978 calls made 961 memories. This was its best arm, and its best on changed
    facts too (78.6).
  - **Documented capture path: 35.1.** `uteke_capture` per turn, then the extract queue.
    - `extract-queue` did **not** need an LLM. It ran its offline rules: 157 sessions, 2,967 facts, 0 failures.
    - Nothing was routed to the Haiku proxy.
    - Each extracted fact is one sentence. Our reading is that most questions need the surrounding detail that
      extraction drops.
  - **Document import of the vault markdown.** 321 files were imported with `uteke_doc_create`, making 2,291 chunks.
    - Default recall (type "all") returned "No results found". We had to pass `type: doc`.
    - With `type: doc` it returns section titles and 200-character snippets: 17.6.
    - Following up with `uteke_doc_get` on the top 5 documents scored 54.1. That is the flow its docs describe for an
      agent.
    - The shipped plugin recalls type "all", so on a docs-only store it injected nothing: 0.0.

### Brutha Solo v1.0.2 (free tier)

Added to this round with the repo owner's approval, overriding the card's original "not testing" line. Brutha is closed source.

- **Binary.** The archive and the binary `brutha-mcp` (sha256 `1c098299…3eb316e`) matched the vendor checksums. The
  binary is an arm64 build, ad-hoc signed and not notarized.
- **Running it.** We copied it into the sandbox and ran it from there; quarantine was not cleared globally.
- **Never installed.** We never ran `brutha-mcp install` or the vendor's install.sh, because both auto-register Brutha
  with every AI client they detect.
- **Free tier only.** Hermes support needs the paid Solo Pro HTTP hooks, which we did not have. We used the free MCP
  stdio path:
  - `memory_save` for each turn and note;
  - `import_docs` for the vault markdown;
  - `memory_search` for recall.
- **Network blocked at the OS level.** Every `brutha-mcp` process ran under `sandbox-exec`.
  - The profile denied all outbound traffic except to localhost, and denied file writes outside the sandbox.
  - Its HOME was a throwaway directory, so `~/.brutha` was created inside the sandbox.
  - `log stream` recorded the denials. Brutha tried DNS (mDNSResponder) twice and was denied both times. Uteke under
    the same profile tried once (logged with 2 duplicate reports). Nothing else was denied for these processes.
  - The binary's strings include `brutha.ergonsun.ai` (license and update checks) and `api.github.com`.
- **Embedding model, fetched by us, not by Brutha.** With the network blocked, its embedder tried to download a model,
  failed, and hung the first call (attempt 1). We pointed `HF_ENDPOINT` at a loopback logger and saw that it wants
  `Xenova/bge-small-en-v1.5`.
  - We downloaded that model ourselves. The `model.onnx` sha256 matched the Hugging Face LFS etag.
  - We seeded it into the sandbox HOME. After that the logger saw zero requests.
- **Raw reply vs hits only.**
  - `memory_search` returns JSON: a `linked_context` block and metadata first, then the ranked `results`.
  - Per-turn raw replies averaged 139,000 characters. The reader caps context at 60,000 characters (the same cap for
    every system since round 3), so the hits were cut off: 10.8.
  - The docs-arm replies were smaller, and the raw reply scored 63.5.
  - The "hits only" arms pass the same top 10 hits, in the same order, with only their text and date: 68.9 per turn,
    71.6 docs.
  - We report both, because what Hermes would see depends on how the client trims tool output.
- **Startup.**
  - Without a `~/.brutha/index` directory (we didn't run the installer, which presumably creates it), the index
    snapshot can't be saved, so every start re-embeds the whole store. That took 75–207 s here, longer while other
    arms were loading the CPU.
  - Once the directory existed, the snapshot loaded in 3 s. Even so, the first search took 112 s, and the first few
    searches after a start took 8–35 s each.
  - A search sent while the startup rebuild was running hung twice on the per-turn store (attempts 1 and 2). Attempt
    3 warmed up the server before asking questions and completed.
- **Contradiction telemetry.** The `resolution_telemetry` table described above is local SQLite. Because the code is
  closed, we can't prove it is never uploaded, but nothing left the sandbox.

## Cost

- **Usage.** 2,025 calls through the round-5 proxy: 7.46 M input tokens and 0.23 M output tokens.
- **Spend.** API-list equivalent $1.49. Actual spend $0, on the Claude subscription via a dedicated local proxy on
  127.0.0.1. It was separate from the live proxy.
- **Errors.** 0.
- **No LLM was needed to store memories.** Holographic's extractor and Uteke's extract queue ran on rules. The only
  model calls outside the reader and judge were local embeddings: Ollama nomic-embed-text, EmbeddingGemma and
  bge-small.

## Sandbox and cleanup

- **Isolation.** Every system ran with its own throwaway HOME / HERMES_HOME outside the live Hermes directory.
  Everything bound to 127.0.0.1, and telemetry was off where the tool allowed it.
- **OS-level containment.** Uteke and Brutha ran under `sandbox-exec`: no outbound network except localhost, and no
  file writes outside the sandbox.
- **Downloads.** Each untrusted download went into its own empty directory, with versions pinned and hashes checked.
- **Cleanup.** After the run we checked that:
  - every port and process this run started is gone;
  - the live Hermes profile, its memory store and launchd were unchanged;
  - `~/.brutha`, `~/.uteke`, `~/.cursor` and `~/.holographic` were never created;
  - `~/.claude`, `~/.claude.json` MCP servers and `~/.codex` were unchanged.
- **Privacy.** Private answers, contexts, logs and the scale filler are not published. The grades file has per-question
  labels only.
