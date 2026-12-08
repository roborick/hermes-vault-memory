# Round 4: the add-ons round 3 skipped

Round 3 left out every system people asked about in the round-2 thread. This round runs them:

- agentsview
- a scale test
- YantrikDB
- graphify
- agentmemory
- claude-mem
- OpenViking tuned with its recommended local models
- Hindsight on local models

Nothing else changed from [round 3](ROUND3.md):

- **Corpus and questions.** Same corpus, same 42 frozen questions (37 answerable, 5 trick).
- **Grading.** Same Haiku reader, judge prompt and replay harness.
- **Score.** Score = (fully right + ½ × partly right) / 37. Treat any gap under about 7 points as noise.

The vault and ripgrep controls were re-run on this round's sandbox: 73.0 and 70.3. Round 3 got 78.4 and 67.6. Both
moves are inside the noise band, which is a useful reminder of how big that band really is.

**Short version:**

- **Nothing new beat the plain vault.** The best new systems tied with it:
  - graphify stacked on the vault: 70.3, no lift over the vault alone (graphify alone: 12.2)
  - agentsview's full-text search: 66.2, with or without local embeddings
- **The memory products landed in the middle or below,** in line with round 3:
  - agentmemory: 52.7 with its tools, 45.9 auto-recall only
  - OpenViking tuned with a Reddit user's local models: 47.3 with the tool, 37.8 auto, against 44.6 / 28.4 on
    defaults. The tool arm's +2.7 is noise; the auto arm's +9.4 is just past the noise band. Its intent model was
    never called on our questions.
  - YantrikDB: 40.5 with the recall tool on the plugin's pinned engine, 43.2 on a newer one. Its auto-recall injected
    nothing. It flagged 197 contradictions, but none got resolved, and it scored 28.6 on the 7 "facts that changed"
    questions, against 92.9 for the vault.
  - claude-mem: 24–28. It is built for coding-tool activity, and its observer made no observations from our chat
    turns.
- **Scale didn't break the simple tools.** At about 54× the corpus, the vault, ripgrep and agentsview all held their
  overall scores within noise.
  - ripgrep slowed from 0.19 s to 7.2 s per query.
  - The vault stayed at 22 ms median, but slipped on the 7 changed-fact questions (92.9 → 64.3).
  - YantrikDB's pinned engine failed every recall at 10× and above. A newer engine held at 36.5, but recall took
    2.2 s.
- **Hindsight on local models could not run.** On a 24 GB Mac, the documented local models would need roughly 3 to
  11 days to digest the corpus, against about 8.5 hours on Haiku.
- **One privacy note.** Even inside a sandbox HOME, claude-mem's worker found the real Claude Code CLI and asked the
  macOS keychain for Claude Code's credentials. Nothing was there to read. Details are in its section.


> **Round 6 note.** "About 7 points" was a rule of thumb. Measured by bootstrap, the 95% interval on one score is about ±11 points; paired gaps against the vault are tighter. Every arm's interval and paired test is in [ROUND6.md](ROUND6.md#item-5-real-error-bars).

## Results

Combined table, percent of the 37 answerable questions, sorted by score. Round-4 rows are in bold. Round-3 rows are
copied from [round3_scorecard.json](round3_scorecard.json); round-4 rows come from
[round4_scorecard.json](round4_scorecard.json), with per-question labels in
[round4_grades_by_question.json](round4_grades_by_question.json). Scale-test arms are in the next section, not here.

- **"auto"** is what the system injects on its own before the model answers (prefetch or auto-recall).
- **"+tool"** adds the system's own search or recall tool, called once with the question.
- **Wrong** counts wrong and stale answers. **Made up** counts confident answers with no basis. **Trick** is the 5
  questions whose answer is not in the corpus; every arm in both rounds got all 5.
- Recall p50 is the time to fetch memory, not to answer. For "own answer" arms it includes the system's own LLM.

| System | Round | Score | Fully right | Wrong | Made up | Missed | Trick | Recall p50 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Vault-memory export + BM25 (round-1 vault arm) | 3 | 78.4 | 56.8 | 0 | 0 | 0 | 5/5 | 3 ms |
| **Vault-memory export + BM25 (control, re-run)** | 4 | 73.0 | 51.4 | 1 | 1 | 0 | 5/5 | 2 ms |
| Hindsight reflect (own answer) | 3 | 73.0 | 51.4 | 2 | 0 | 0 | 5/5 | 43.43 s |
| Hermes session_search, limit 8, full sessions | 3 | 71.6 | 54.1 | 2 | 0 | 2 | 5/5 | 32 ms |
| **Plain markdown + ripgrep (control, re-run)** | 4 | 70.3 | 54.1 | 1 | 0 | 4 | 5/5 | 0.19 s |
| **graphify graph + vault BM25** | 4 | 70.3 | 45.9 | 2 | 0 | 0 | 5/5 | 0.15 s |
| vault-memory plugin `vault_search` (defaults) | 3 | 68.9 | 48.6 | 3 | 0 | 1 | 5/5 | 5 ms |
| Plain .md log + ripgrep | 3 | 67.6 | 45.9 | 0 | 0 | 4 | 5/5 | 0.17 s |
| **agentsview v0.50.0 MCP search, FTS** | 4 | 66.2 | 45.9 | 1 | 0 | 4 | 5/5 | 0.33 s |
| **agentsview v0.50.0 MCP search, hybrid (local embeddings)** | 4 | 66.2 | 45.9 | 3 | 0 | 2 | 5/5 | 0.36 s |
| Hermes session_search, defaults | 3 | 66.2 | 45.9 | 0 | 0 | 5 | 5/5 | 14 ms |
| Hindsight auto-recall + `hindsight_recall` tool | 3 | 58.1 | 37.8 | 3 | 0 | 4 | 5/5 | 6.54 s |
| Memanto own answer | 3 | 58.1 | 43.2 | 4 | 0 | 6 | 5/5 | 4.06 s |
| Hindsight auto-recall, `recall_sync: true` | 3 | 55.4 | 27.0 | 2 | 0 | 4 | 5/5 | 3.52 s |
| **agentmemory auto-recall + memory tools** | 4 | 52.7 | 32.4 | 5 | 0 | 5 | 5/5 | 50 ms |
| Mnemoteca (agent decides what to save) | 3 | 52.7 | 29.7 | 2 | 0 | 7 | 5/5 | 0.73 s |
| OpenViking auto-recall + `viking_search` | 3 | 52.7 | 35.1 | 2 | 0 | 9 | 5/5 | 0.54 s |
| Mnemosyne tuned + tool | 3 | 51.4 | 29.7 | 2 | 0 | 7 | 5/5 | 0.11 s |
| **OpenViking tuned + tool** | 4 | 47.3 | 27.0 | 8 | 0 | 4 | 5/5 | 3.33 s |
| Honcho auto-recall + `honcho_search` | 3 | 47.3 | 24.3 | 2 | 0 | 9 | 5/5 | 2.23 s |
| **agentmemory /search + memory tools** | 4 | 45.9 | 24.3 | 3 | 0 | 9 | 5/5 | 55 ms |
| **agentmemory 0.9.33 auto-recall (/recall)** | 4 | 45.9 | 27.0 | 4 | 0 | 9 | 5/5 | 30 ms |
| Memanto auto-recall | 3 | 45.9 | 32.4 | 4 | 1 | 9 | 5/5 | 69 ms |
| Memanto auto-recall + tool | 3 | 45.9 | 27.0 | 3 | 0 | 10 | 5/5 | 0.14 s |
| **OpenViking default + tool** | 4 | 44.6 | 27.0 | 5 | 1 | 8 | 5/5 | 0.51 s |
| **YantrikDB recall tool (engine 0.26.0)** | 4 | 43.2 | 21.6 | 5 | 0 | 8 | 5/5 | 29 ms |
| **YantrikDB recall tool (engine 0.23.6)** | 4 | 40.5 | 18.9 | 4 | 0 | 10 | 5/5 | 26 ms |
| **agentmemory /search** | 4 | 40.5 | 21.6 | 7 | 0 | 8 | 5/5 | 29 ms |
| Mem0 auto-recall + `mem0_search` | 3 | 39.2 | 18.9 | 3 | 0 | 12 | 5/5 | 0.15 s |
| **OpenViking tuned (Qwen3 embed + rerank, intent model)** | 4 | 37.8 | 21.6 | 8 | 0 | 9 | 5/5 | 3.23 s |
| Mem0 auto-recall | 3 | 36.5 | 13.5 | 4 | 0 | 11 | 5/5 | 67 ms |
| Mnemosyne tuned, auto-recall | 3 | 36.5 | 27.0 | 3 | 0 | 17 | 5/5 | 73 ms |
| **OpenViking default (re-run)** | 4 | 28.4 | 16.2 | 4 | 1 | 17 | 5/5 | 0.31 s |
| **claude-mem MCP search tools** | 4 | 28.4 | 18.9 | 4 | 0 | 19 | 5/5 | 0.13 s |
| Hermes session_search, real install (Kanban hidden) | 3 | 27.0 | 13.5 | 8 | 0 | 14 | 5/5 | 14 ms |
| **claude-mem session-start block + prefetch** | 4 | 25.7 | 18.9 | 4 | 0 | 21 | 5/5 | 0.20 s |
| Honcho dialectic (`honcho_chat`, own answer) | 3 | 25.7 | 13.5 | 9 | 0 | 13 | 5/5 | 5.74 s |
| OpenViking auto-recall | 3 | 25.7 | 16.2 | 4 | 0 | 19 | 5/5 | 0.25 s |
| **claude-mem v17.3.0 prefetch** | 4 | 24.3 | 13.5 | 4 | 0 | 20 | 5/5 | 0.18 s |
| ByteRover auto-recall + `brv_query` | 3 | 18.9 | 13.5 | 1 | 0 | 26 | 5/5 | 2.50 s |
| Limbic auto-recall + tool | 3 | 17.6 | 13.5 | 2 | 0 | 26 | 5/5 | 0.78 s |
| Limbic auto-recall | 3 | 14.9 | 8.1 | 3 | 0 | 25 | 5/5 | 0.77 s |
| **graphify v0.9.128 graph only** | 4 | 12.2 | 0.0 | 0 | 0 | 28 | 5/5 | 0.15 s |
| Hindsight auto-recall (defaults) | 3 | 10.8 | 5.4 | 0 | 0 | 31 | 5/5 | 3.12 s |
| ByteRover auto-recall | 3 | 6.8 | 2.7 | 3 | 0 | 30 | 5/5 | 1.28 s |
| **YantrikDB auto-recall (engine 0.26.0)** | 4 | 0.0 | 0.0 | 0 | 0 | 37 | 5/5 | — |
| **YantrikDB plugin v0.28.0 auto-recall (engine 0.23.6)** | 4 | 0.0 | 0.0 | 0 | 0 | 37 | 5/5 | — |
| Honcho auto-recall (defaults) | 3 | 0.0 | 0.0 | 1 | 0 | 36 | 5/5 | 2.11 s |
| Mnemosyne default | 3 | 0.0 | 0.0 | 1 | 0 | 36 | 5/5 | 30 ms |
| Mnemosyne default + tool | 3 | 0.0 | 0.0 | 1 | 0 | 36 | 5/5 | 40 ms |
| No memory | 3 | 0.0 | 0.0 | 1 | 0 | 36 | 5/5 | — |
| **Hindsight on local models (Gemma 3 12B / Gemma 4 E2B)** | 4 | could not run | | | | | | |

## Scale test

The scale test asks whether retrieval falls apart once the real notes are buried in unrelated history.

**How the filler was built:**

- **Generator.** The filler came from a seeded template generator ([bakeoff/scale_filler.py](../bakeoff/scale_filler.py)).
  It uses no LLM, no client data and no real names.
- **Vocabulary.** Names, hosts and IDs are random. The word lists come from a vocabulary file.
  - We used a private vocabulary picked to overlap the real corpus's keywords. Publishing it would describe the
    private corpus, so it stays private.
  - [scale_vocab.example.json](../bakeoff/scale_vocab.example.json) has the same shape with generic words. Fill it
    from your own notes to rerun the test.
  - Run: `--memories 100000 --sessions 11000 --seed 4`. We checked that a fresh run reproduces our filler
    byte for byte (sha256 a8cb342a…).
- **What it writes.** Plausible but fake ops chatter: deploys, tickets, reminders and config changes. It shares
  vocabulary with the real corpus on purpose, so the search has to tell them apart.
- **Privacy.** The filler itself stays private. Only the generator and the results are published.
- **Sizes.**
  - "x10": 18,930 filler sessions, 15.7 MB of text.
  - "~54×": 111,000 sessions, 84.6 MB of text against 1.48 MB real.
- **Same treatment for every system.** Every system got the same filler through its own write path, on top of the
  same 1× hook-replayed store.

| System | Score 1× / x10 / ~54× | Recall p50 1× / x10 / ~54× | Recall p95 1× / x10 / ~54× | Build at ~54× |
|---|---|---|---|---|
| Vault BM25 | 73.0 / 66.2 / 73.0 | 2 / 9 / 22 ms | 3 / 22 / 126 ms | 20 s index; 486 MB notes + 217 MB index |
| ripgrep | 70.3 / 62.2 / 68.9 | 0.19 / 1.64 / 7.19 s | 0.25 / 2.62 / 11.66 s | 29 s to write; 482 MB on disk |
| agentsview FTS | 66.2 / 70.3 / 64.9 | 0.33 / 0.59 / 0.71 s | 0.60 / 1.15 / 1.16 s | 434 s sync; 663 MB data dir |
| YantrikDB tool, engine 0.23.6 (plugin pin) | 40.5 / 0.0 / 0.0 | 26 / 21 / 199 ms (errors) | 38 / 33 / 319 ms | 8,197 s fill (27 rec/s, 40,538 queue-full backoffs); 1.6 GB |
| YantrikDB tool, engine 0.26.0 | 43.2 / 37.8 / 36.5 | 29 / 334 / 2,231 ms | 57 / 473 / 2,854 ms | 7,117 s fill (31 rec/s, 42,558 queue-full backoffs); 1.7 GB |

**What we saw:**

- **The vault, ripgrep and agentsview held.**
  - Every move between 1×, x10 and ~54× sits inside the ±7 noise band.
  - The x10 dips for the vault and ripgrep recovered at ~54×, so they are noise, not a trend.
  - Latency is where scale shows. ripgrep went from 0.19 s to 7.2 s per query, which is a real cost in an interactive
    loop. The vault stayed at 22 ms median, but its p95 grew from 3 ms to 126 ms. agentsview stayed under 1.2 s.
- **Where the vault did degrade: facts that changed.** On the 7 questions whose answer was later superseded, the
  vault fell from 92.9 at 1× to 78.6 at x10 and 64.3 at ~54×. ripgrep fell from 85.7 to 64.3.
  - At ~54× the vault lost one question outright: the reader couldn't find the answer and said "I don't know".
  - Two more dropped from right to partial. The judge's own note on one of them says it is borderline.
  - No vault answer gave the old, superseded value. ripgrep at ~54× gave one wrong answer.
  - Seven questions is a small slice, so treat this as a direction, not a measurement. It is the one slice that moved
    the same way for both file-based tools.
- **YantrikDB on its pinned engine broke at scale.**
  - The plugin pins `yantrikdb<0.24.0`. On engine 0.23.6 every recall at x10 and ~54× failed with a SQLite error:
    the query bound more than 32,766 variables (`variable number must be between ?1 and ?32766`).
  - The tool returned that error instead of memories, the reader answered "I don't know", and both scale points
    score 0.
  - We re-ran with engine 0.26.0, which is outside the plugin's pin. Recall worked and the score held within noise
    at x10 (43.2 → 37.8). At ~54× it scored 36.5, just inside the noise band of its 1× 43.2, but recall slowed
    from 29 ms to 2.2 s per query.
  - Ingest speed is the other cost. Filling ~54× through the plugin's write path took about 2 hours on this Mac
    (7,117 s on 0.26.0, 8,197 s on 0.23.6), against seconds to minutes for the file-based tools.
- **Hindsight and Honcho were not run at scale.** The spec allowed skipping them. Hindsight needed 1,967 LLM calls
  and about 8.5 hours to ingest and consolidate the 1× corpus, so ~54× is far out of reach. Both are skipped, not
  extrapolated.

## System notes and caveats

### agentsview v0.50.0

- **Setup.**
  - It indexed the replayed Hermes session store through its real sync path and was queried through its MCP
    `search` tool.
  - The spec asked for v0.48.0. v0.50.0 was current when we ran it and has the same search surface.
  - Telemetry was off and it bound to 127.0.0.1.
- **FTS and hybrid scored the same (66.2).**
  - The hybrid arm embedded the store with `nomic-embed-text`. It was served by the Mac's existing Ollama on
    127.0.0.1, read-only, with no models added or changed.
  - Adding embeddings changed which questions it got wrong or missed, not the score.
- **No LLM calls at ingest.** Sync took 4 s at 1×, 65 s at x10 and 434 s at ~54×.
- **Size and speed at 1×.** sessions.db 9.4 MB, plus 11 MB of vectors for the hybrid arm (1,659 chunks, built in
  51 s). Recall p50 / p95: 0.33 / 0.60 s (FTS), 0.36 / 0.62 s (hybrid).
- **Network.** At startup the server fetched public model-pricing catalogs (GitHub, OpenRouter). It bound to
  127.0.0.1 and had no sync or push target configured.

### YantrikDB (Hermes plugin v0.28.0, embedded mode)

- **No LLM calls.** Ingest went through the plugin's hooks with defaults and took 26 minutes for the 1× corpus.
- **Auto-recall injected nothing on every question,** in both engine versions (context length 0 to 21 characters).
  Our questions arrive as the first turn of a fresh session, and the plugin's prefetch returned nothing there. We
  didn't chase this further.
- **The recall tool is the useful path:** 40.5 on the pinned engine 0.23.6 and 43.2 on 0.26.0.
- **The 0.26.0 rows run outside the plugin's version pin.** We note this because it is not what a normal install
  gets.
- **Contradiction handling, its main claim, on the 7 "facts that changed" questions:**
  - Recall tool: 28.6 on both engines (no fully right answers on 0.23.6, partial on 4). The vault got 92.9 on the
    same 7.
  - The engine did notice contradictions. After the 1× ingest (engine 0.23.6) it reported 197 open conflicts, 0
    resolved and 0 records superseded. Its read policy is
    `exclude_superseded`, so with nothing superseded, old and new facts were both served.
  - A sample of 50 conflicts (one page of `yantrikdb_conflicts`, on a copy of the 0.26.0 store) were all automatic
    substitution flags: roles (22), cloud providers (15) and programming languages (13). We didn't map them to the 7 questions.
  - Resolving a conflict takes an explicit `yantrikdb_resolve_conflict` call from the agent. A replay has no agent
    deciding those, and auto-recall injected nothing, so the conflicts never reached the reader. In a live session
    the plugin can show open conflicts to the agent, which could resolve them. This test doesn't measure that.
  - Each result carries a `why_retrieved` list (for example "recent", "keyword_match", "multi-lane agreement"). We
    kept these in the private logs, per the spec. Because every item was written during the replay, "recent" means
    replay time, not when the fact was first said, so recency can't order old and new facts here.
- **The SQLite file was only ever opened by YantrikDB itself,** per the README warning. Sizes and stats came from its
  own API or from a separate process.

### graphify v0.9.128

- **graphify is built for codebases, not chat logs.** Its graph of our corpus had 444 nodes, 266 edges and 179
  communities. Alone it answered almost nothing (12.2).
- **Stacked on the vault it scored 70.3,** which is no lift over the vault by itself.
- **Build.** The LLM pass used the `openai` backend pointed at the local proxy. The first pass returned hollow
  extractions, so the build was re-run with a 20k token budget. The build took 213 s and 11 calls, about $0.30
  API-equivalent. The graph is 0.4 MB (`graph.json`); the whole output folder is 2.4 MB.

### agentmemory 0.9.33

- **Setup.**
  - It ran as its own server on non-default ports with a dummy key, installed with `--ignore-scripts`.
  - Extraction and summaries used Haiku through the proxy. Embeddings used its local default.
- **Per-turn capture is truncated by the plugin** to 500 user / 2,000 assistant characters, per its catalog
  disclosure.
  - We kept the default because that is how people run it.
  - This is a likely reason it lost details that sit deep in long assistant turns.
- **Ingest.** 814 turns from 321 sessions went through its hooks, with 157 session ends. 63 session summaries failed on the first pass, and
  we re-ran them through `/summarize` (63 of 63 succeeded). Then we ran `/consolidate-pipeline` once, giving 157
  session summaries, 17 semantic facts and 4 insights. The questions saw fully processed memory. All of this took
  229 LLM calls, about $0.15 API-equivalent.
- **Scored both ways, per the spec:** auto-recall (45.9; 40.5 for `/search`) and auto-recall plus its tools (52.7).

### claude-mem v17.3.0

- **claude-mem is built to record coding-tool activity** (reads, edits, runs) plus summaries.
  - Our corpus is mostly chat transcripts, with tool calls flattened into text.
  - It got turn-by-turn replay through its hooks like everyone else, but it isn't seeing the kind of input it was
    designed for. Read its scores with that in mind.
- **Setup.**
  - Its observer used Haiku through the proxy (`openai-compatible` provider). Both ingests together made 476 calls,
    about $0.37 API-equivalent.
  - Its worker and Chroma bound to 127.0.0.1, and media capture was off.
  - Its installer turned media capture back on once, and we turned it off again.
- **Privacy note: it reached outside the sandbox HOME.** Its worker, on each start, did two things we didn't ask for:
  - It found the real Claude Code CLI at `~/.local/bin/claude` in the Mac user's real home, outside the sandbox, logging
    "Using Claude CLI v2.1.308".
  - It asked macOS for the keychain item "Claude Code-credentials" for the real login user. A throwaway HOME does
    not isolate the macOS keychain. On this Mac that item doesn't exist, so the lookup failed and nothing was read.
  - Our observer was set to the `openai-compatible` provider pointed at the local proxy, so the CLI wasn't used for
    observations. But on a machine where Claude Code is logged in, claude-mem will look for those credentials.
    Know this before you install it.
- **Its observer made no observations from the chat turns.** All 164 stored observations are the 164 notes written
  through the memory tool. That alone explains most of its low score on this corpus.
- **Scores:** prefetch 24.3, session-start block plus prefetch 25.7, MCP search tools 28.4.
- **Bare-prompts arm.** We tried a second ingest with `OBSERVE_BARE_PROMPTS=true`. It made more observer calls but
  still produced no new observations, so it isn't scored separately.

### OpenViking: default re-run and tuned

Both runs used the same OpenViking build and plugin as round 3, with Haiku as the main LLM through the proxy.

**Default re-run:**

- **Scores.** 28.4 auto, 44.6 with the tool. Round 3 got 25.7 and 52.7.
- **Timing and cost.** Ingest 139 s, background drain 17 min, 246 Haiku calls. 9 of those calls were Haiku safety
  refusals on extraction prompts.

**Tuned run, following the setup of a Reddit user who runs OpenViking well (u/Only-An-Egg).** Three local models, all served by llama.cpp b13069 on
127.0.0.1:

- **Embedder:** Qwen3-Embedding-0.6B, Q8_0, last-token pooling, 1,024 dims.
- **Reranker:** Qwen3-Reranker-0.6B, Q8_0.
- **Intent / query planner:** `guoxuter/ov_intent_analysis_sft` (Q8_0), a community Qwen3.5-0.8B fine-tune, not
  an official volcengine model. We loaded the GGUF weights only, with no remote code.
  Settings: ctx 16384, max_tokens 512, temperature 0, top_p 1, top_k 0.
- **What we could not use.** The reference setup also runs Qwen3.6-35B-A3B as the main model. That does not fit in
  24 GB next to live Honcho and Ollama on this Mac, so the main LLM stayed Haiku, as for every other system. This is
  the biggest difference from his setup.
- **`ov.conf` changes from default:**
  - `embedding` points at the local Qwen3 embedder (openai-compatible, dimension 1024).
  - `rerank` points at the local Qwen3 reranker.
  - `query_planner.model` is the intent model.
  - Everything else, including Haiku as the VLM/LLM, is as in the default home.
- **First attempt failed.** We ran 4 slots × 2,048 tokens on the embedding server. OpenViking embeds up to about
  4,096 tokens per input, so embedding failed. The second attempt used 2 slots × 8,192 tokens and completed.
- **Second attempt:**
  - Timing: ingest 55 s, drain 38 min, 231 Haiku calls (about $0.69 API-equivalent).
  - Local model calls: about 1,360 embedding calls and 6,100 rerank calls (counted from the
    server logs).
  - Memory: the three model servers together used about 5 GB of RAM. They were unloaded afterwards.
- **Result.** 37.8 auto and 47.3 with the tool. That is +9.4 and +2.7 over defaults, within noise for the tool arm
  and just past the noise band for auto.
- **The intent model was never called on our questions.**
  - OpenViking only runs intent analysis or query expansion when the search carries session context: a session id
    with a summary or recent messages.
  - Our questions arrive as the first turn of a fresh session, so the planner path is skipped by design. Its server
    logged only our smoke test.
  - This tuned score therefore measures the embedder and reranker, not the intent model. A test with warm sessions
    would be needed to measure that part.

### Hindsight on local models: could not run

The spec asked for the largest local model that fits in RAM, consolidation drained to 100%, and a comparison against
round 3's Haiku-backed run (73.0 reflect, 58.1 recall tool).

**Setup.** Same plugin, same `hindsight-api` 1.3.1 and same `local_embedded` mode as round 3. Only the LLM changed.
It was served by llama.cpp on 127.0.0.1 using Hindsight's `openai_compatible` provider with its local-server
settings (schema-enforced JSON, 2 concurrent calls).

**Two real attempts,** each on the first 12 items of the real corpus through the real hooks:

| Model | Why this one | Wall time | Retain | Consolidation left at stop | Output tokens |
|---|---|---|---|---|---|
| Gemma 3 12B it, Q4_K_M (7.3 GB) | Largest that fits next to live services; Hindsight's default for Ollama (`gemma3:12b`) | 45 min | done, 0 failed | 112 pending, 28 observations | 28,291 (~10 tok/s) |
| Gemma 4 E2B it, Q4_K_M (3.5 GB) | Hindsight's default for llama.cpp (`gemma-4-e2b-it`) | 41 min | done, 0 failed | 39 pending, 72 observations | 96,367 (~40 tok/s) |

**Both models worked:**

- Every retain succeeded.
- Consolidation produced real observations.
- Nothing failed.

**Both were far too slow.** Neither finished consolidating 12 of the 978 corpus items in about 40 minutes.

**Projection to the full corpus:**

- **By output volume.** Round 3's Haiku run generated 9.9 M output tokens to ingest and consolidate the full
  corpus. At the measured rates that is about 69 hours on Gemma 4 E2B and about 11 days on Gemma 3 12B.
- **By item count.** The probe's pace gives more than 54 hours, so the two estimates agree.
- **For comparison,** Haiku took 1 h 56 min to ingest plus 6 h 35 min to drain.

**Decision.** This card has a 24-hour budget, so we stopped after the two probes and report "could not run".

**RAM, disk and cost.** $0 API cost. The model weights were 7.3 GB and 3.5 GB on disk and were held in RAM by our own
llama.cpp server while it ran; we unloaded each one after its probe. Hindsight's own local memory server (Postgres plus
its embedding models) used about 5 GB of disk per probe home. Live Ollama wasn't touched.

**Is "basically free" also "just as good"?** We can't answer the "as good" half, because neither probe got far enough
to ask questions, and scoring a 12-item store against the full question set would be meaningless. What we can say: on
this hardware it is not "basically free" in time. Haiku took about 8.5 hours. The fastest local option would take about
three days, and the one closest to Hindsight's quality recommendation would take about eleven.

**What this means for local Hindsight.** On a 24 GB Apple-silicon laptop, Hindsight's consolidation is the
bottleneck. A personal-size history takes days, not hours. Expect to need a much faster local model server, or to let
it run for days.

## Cost

- **Usage.** 4,184 calls through the round-4 proxy: 28.8 M input tokens and 2.82 M output tokens.
- **Spend.** API-list equivalent $5.78. Actual spend $0, on the Claude subscription via a dedicated local proxy on
  127.0.0.1.
- **Errors.** 9, all OpenViking-default Haiku safety refusals.
- **Local models.** The OpenViking-tuned models and the Hindsight probes ran on this Mac at no API cost.

## Sandbox and cleanup

- **Isolation.** Every system ran with its own throwaway HOME / HERMES_HOME outside the live Hermes directory.
  Everything bound to 127.0.0.1, and telemetry was off where the tool allowed it.
- **Downloads.** Each untrusted download went into its own empty directory, with versions pinned and hashes checked.
- **Cleanup.** After the run we checked that:
  - every port and process this run started is gone;
  - the live Hermes profile, its memory store and launchd were unchanged.
- **Privacy.** Private answers, contexts, logs and the scale filler are not published. The grades file has per-question
  labels only.
