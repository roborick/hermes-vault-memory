# Round 3: replaying chats turn by turn, and letting every system finish first

Rounds [1](../REPORT.md) and [2](ROUND2.md) got two fair criticisms:

1. **Memory was loaded the wrong way.** Round 1 saved each whole session through each system's save API. Hermes
   doesn't feed a memory provider like that. It calls the provider's hooks one turn at a time while the user chats.
2. **Hindsight was graded half done.** Its background consolidation was about 6% complete when we asked the
   questions.

Round 3 fixes both and reruns every system. The corpus, the 42 frozen questions (37 answerable and 5 trick), the
Haiku reader, the judge prompt and the scoring are the same as rounds 1 and 2. Score = (fully right + ½ × partly
right) / 37. Treat any gap under about 7 points as noise.


> **Round 6 note.** "About 7 points" was a rule of thumb. Measured by bootstrap, the 95% interval on one score is about ±11 points; paired gaps against the vault are tighter. Every arm's interval and paired test is in [ROUND6.md](ROUND6.md#item-5-real-error-bars).

## Method

### How memory was fed

Every chat session was replayed **oldest first, one turn at a time**, through the system's real Hermes integration.
That means its plugin from the Hermes plugin catalog, running in its own throwaway `HERMES_HOME` and driven by Hermes'
own `MemoryManager`: the same calls a live Hermes session makes.

| What | Hook calls (memory providers) | Count |
|---|---|---|
| Each session (chat or Kanban) | `initialize_all` then `shutdown_all` | 321 each (157 sessions + 164 notes) |
| Each user/assistant turn | `on_turn_start`, then `sync_all` (the provider's `sync_turn`) | 814 each |
| End of each chat or Kanban session | `on_session_end` with that session's messages | 157 |
| Each note from the old built-in memory tool | `on_memory_write("add", "memory", text)`, the normal "remember" path | 164 |

- **Kanban tasks** were replayed as their own sessions: the brief, then the outcome turns.
- **Background writes were allowed to land after every turn.** The replay waited for each provider's own
  background write (thread or queue) before sending the next turn. Otherwise a fast replay would make a provider
  skip or drop writes that a person typing at normal speed would not.
- **Every provider received exactly the counts above.** Each run's logged hook counts were checked against this
  table.

Systems that are not memory providers got whatever they persist in a live install:

| System | What it received per turn / session |
|---|---|
| Hermes `session_search` | Each turn written into a Hermes session store (`state.db`) as two messages with the turn's own timestamp, then the session ended. "Full" variant: every session and note is searchable. "Real install" variant: Kanban sessions are stored as Kanban sessions (which `session_search` hides), and the old memory-tool notes are absent. |
| vault-memory plugin | The same session store, plus the plugin's own `on_session_finalize` export after each session (one Markdown note per session plus its FTS index). |
| Plain .md + ripgrep | Each turn appended to that session's Markdown file as it happened. |
| Mnemoteca (no Hermes plugin) | The AGENTS.md-style workflow its README recommends. **An agent (Haiku) decided after each turn what to save** with `mnemoteca add`, plus one pass at the end of each session. Old notes were added verbatim. That came to 814 turn decisions, 157 end-of-session passes and 3,498 saved memories. |
| No memory | Nothing. |

### Processing was allowed to finish before any question

Every system's background work was drained before the first question, and the wait was recorded.

| System | What we waited for | Ingest wall time | Drain after ingest |
|---|---|---|---|
| **Hindsight** | Consolidation at **100%**: 0 pending, 0 failed, 2,030 of 2,030 operations completed, 10,659 observations | 1 h 56 m | **6 h 35 m** |
| Honcho | Deriver queue empty (1,655 of 1,655 tasks completed) | 1 h 10 m | 2.5 m |
| OpenViking | Server-side `/system/wait` reports every queue empty | 2 m | 23.5 m |
| Memanto | Server index count stable at its final value | 5 s | 23 m |
| Mnemosyne (default / tuned) | One forced `mnemosyne_sleep` over all sessions (its consolidation), run to completion | 1–2 m | 67 m / 61 m |
| Mem0 | No background queue after the per-turn sync threads (waited on each turn) | 1 h 41 m | 0 |
| ByteRover | Every curate task its daemon started had finished, then 5 minutes with no LLM calls | 6 h 56 m | 9 m |
| Mnemoteca | Synchronous (the agent's `add` calls return when saved) | 3 h 1 m | 0 |

### How questions were asked

Each question was asked as **the first turn of a brand-new chat**: `initialize_all`, `on_turn_start`, then
`prefetch_all(question)`. Whatever that returned is what Hermes would auto-inject, and it went to the shared Haiku
reader. Three arms per system where the system offers them:

- **auto-recall:** the auto-injected context only.
- **+ tool:** auto-injected context plus one call of the system's own search tool with the question, the way the
  agent would call it.
- **own answer:** the system's built-in answering feature (Hindsight `reflect`, Honcho dialectic via `honcho_chat`,
  Memanto's answer), graded as is with no reader.

### Configuration

Every system was set up the way its Hermes docs recommend. The only changes were the ones needed to run locally
on the subscription with no managed cloud. **Every non-default setting is listed in
[Settings](#non-default-settings).**

**Hindsight in particular** (catalog pin `0aca9f80`, server 1.3.1): we used the plugin's documented local mode
(`local_embedded`, a local daemon plus Postgres) with every retain, recall and reflect setting left at its
default:
- `auto_retain` on, retaining after every turn (`retain_every_n: 1`), asynchronously (`retain_async: true`).
- `auto_recall` on, recall budget `mid`, reflect budget the same.
- `recall_prefetch_method: recall`, `recall_sync: false`.

The changes were:
- The LLM: Haiku through the subscription proxy.
- `idle_timeout: 0`, so the daemon would not shut down during a 9-hour run.
- `timeout: 600`, so long retains on a busy machine would not time out.

We then also ran one extra arm with `recall_sync: true` (explained below).

## Results

Every arm refused all 5 trick questions. Only one answer in the whole round was made up (Memanto auto-recall,
one question).

| Arm | Score | Fully right | Wrong / made-up / missed | Recall p50 / p95 | Reader prompt tok/q | API-equiv. $/mo chat / +Kanban | Round 1 (or 2) |
|---|---|---|---|---|---|---|---|
| Vault-memory export + BM25 (round-1 vault arm) | **78.4%** | 56.8% | 0 / 0 / 0 | 3 / 6 ms | 14,394 | $0 | 76–78 (r2: 82) |
| **Hindsight reflect (own answer)** | **73.0%** | 51.4% | 2 / 0 / 0 | 43 / 70 s | – | $116 / $932 | 77 |
| Hermes session_search, limit 8, full sessions | **71.6%** | 54.1% | 2 / 0 / 2 | 32 / 45 ms | 15,142 | $0 | r2: 70 |
| vault-memory plugin `vault_search` (its defaults) | **68.9%** | 48.6% | 3 / 0 / 1 | 5 / 20 ms | 7,172 | $0 | new |
| Plain .md log + ripgrep | **67.6%** | 45.9% | 0 / 0 / 4 | 0.18 / 0.24 s | 15,350 | $0 | 70 |
| Hermes session_search, defaults | **66.2%** | 45.9% | 0 / 0 / 5 | 14 / 19 ms | 4,587 | $0 | r2: 62 |
| Hindsight auto-recall + `hindsight_recall` | **58.1%** | 37.8% | 3 / 0 / 4 | 6.5 / 7.3 s | 11,218 | $116 / $932 | 70 |
| Memanto own answer | **58.1%** | 43.2% | 4 / 0 / 6 | 4.1 / 12.6 s | – | $0 | – |
| Hindsight auto-recall, `recall_sync: true` | **55.4%** | 27.0% | 2 / 0 / 4 | 3.5 / 3.8 s | 9,361 | $116 / $932 | – |
| Mnemoteca (agent decides what to save) | **52.7%** | 29.7% | 2 / 0 / 7 | 0.73 / 0.90 s | 1,284 | $11 / $87 | r2: 62 |
| OpenViking auto-recall + `viking_search` | **52.7%** | 35.1% | 2 / 0 / 9 | 0.54 / 1.0 s | 14,543 | $12 / $93 | r2: 37 |
| Mnemosyne tuned + tool | **51.4%** | 29.7% | 2 / 0 / 7 | 0.11 / 0.13 s | 3,986 | $8 / $63 | r2: 51 |
| Honcho auto-recall + `honcho_search` | **47.3%** | 24.3% | 2 / 0 / 9 | 2.2 / 2.3 s | 2,080 | $18 / $147 | 77 |
| Memanto auto-recall | **45.9%** | 32.4% | 4 / 1 / 9 | 0.07 / 0.13 s | 8,150 | $0 | 69 |
| Memanto auto-recall + tool | **45.9%** | 27.0% | 3 / 0 / 10 | 0.14 / 0.22 s | 15,966 | $0 | 69 |
| Mem0 auto-recall + `mem0_search` | **39.2%** | 18.9% | 3 / 0 / 12 | 0.15 / 0.24 s | 3,072 | $13 / $103 | 60 |
| Mem0 auto-recall | **36.5%** | 13.5% | 4 / 0 / 11 | 0.07 / 0.09 s | 1,648 | $13 / $103 | 60 |
| Mnemosyne tuned, auto-recall | **36.5%** | 27.0% | 3 / 0 / 17 | 0.07 / 0.09 s | 1,412 | $8 / $63 | r2: 51 |
| Hermes session_search, real install (Kanban hidden) | **27.0%** | 13.5% | 8 / 0 / 14 | 14 / 20 ms | 5,403 | $0 | r2: 38 |
| OpenViking auto-recall | **25.7%** | 16.2% | 4 / 0 / 19 | 0.25 / 0.62 s | 8,571 | $12 / $93 | r2: 37 |
| Honcho dialectic (`honcho_chat`, own answer) | **25.7%** | 13.5% | 9 / 0 / 13 | 5.7 / 10.7 s | – | $18 / $147 | 77 |
| ByteRover auto-recall + `brv_query` | **18.9%** | 13.5% | 1 / 0 / 26 | 2.5 / 18.1 s | 8,451 | $160 / $1,280 | 23 |
| Limbic auto-recall + tool | **17.6%** | 13.5% | 2 / 0 / 26 | 0.78 / 1.7 s | 2,105 | $0 | 24 |
| Limbic auto-recall | **14.9%** | 8.1% | 3 / 0 / 25 | 0.77 / 1.7 s | 1,382 | $0 | 24 |
| Hindsight auto-recall (defaults) | **10.8%** | 5.4% | 0 / 0 / 31 | 3.1 / 3.1 s | 2,428 | $116 / $932 | 70 |
| ByteRover auto-recall | **6.8%** | 2.7% | 3 / 0 / 30 | 1.3 / 8.1 s | 5,922 | $160 / $1,280 | 23 |
| Honcho auto-recall (defaults) | **0.0%** | 0.0% | 1 / 0 / 36 | 2.1 / 2.1 s | 748 | $18 / $147 | 77 |
| Mnemosyne default (with or without tool) | **0.0%** | 0.0% | 1 / 0 / 36 | 0.03 / 0.06 s | 748 | $5 / $42 | r2: 1 |
| No memory | **0.0%** | 0.0% | 1 / 0 / 36 | – | 748 | $0 | 1 |

"Missed" means the arm said it didn't know. An empty context gives the reader a 748-token prompt, which is
why several rows show exactly that.

**Cost.** Nothing here cost us money. Every LLM call in round 3 (ingest, consolidation, recall, own answers, the
reader and the judge) went to Claude Haiku through a Claude subscription. The calls ran via the Claude Agent SDK
runtime behind a small local proxy, the same setup as rounds 1 and 2. The $/mo columns are what the same memory
work would cost at Haiku API list prices **without** a subscription, for this user's volume. We used round 1's
formula: (ingest + drain cost) ÷ corpus tokens × monthly tokens × 1.25, at about 4M tokens a month of chat and
32M with Kanban. They cover saving and consolidating only. The own-answer features also make an LLM call for every
question, and that cost is not included.

### Ingest and processing cost

| System | LLM calls (ingest + drain) | Tokens in / out | API-equiv. $ for the corpus | Disk | RAM (running) |
|---|---|---|---|---|---|
| ByteRover | 4,310 + 97 | 110.9M / 6.3M | $11.89 | 15 MB | 0.24 GB (Node daemon + agent) |
| Hindsight | 1,338 + 629 | 27.2M (ingest 12.1M + drain 15.1M) / 9.9M | $8.66 | 389 MB | 0.73 GB (API + Postgres) |
| Honcho | 1,019 + 14 | 7.7M / 1.7M | $1.36 | 293 MB | 1.0 GB (5 containers) |
| Mem0 | 814 + 0 | 12.0M / 0.9M | $0.96 | 21 MB + Ollama | library + Ollama |
| Mnemoteca (agent) | 971 | 2.1M / 0.75M | $0.80 | 875 MB (incl. local model) | CLI |
| OpenViking | 33 + 189 | 3.6M / 1.0M | $0.87 | 32 MB | 71 MB |
| Mnemosyne tuned / default | 0 + 718 / 0 + 637 | 1.3M / 0.6M; 0.9M / 0.4M | $0.59 / $0.39 | 99 / 85 MB | plugin + local model |
| Memanto | 0 (local embeddings) | – | $0 | 2 MB + Ollama | 0.54 GB (2 containers) |
| Limbic, vault, session_search, md+rg | 0 | – | $0 | 2–45 MB | none |

**Round 3 total: 14,244 Haiku calls** through the proxy (all arms, smoke tests, readers and the judge), 198.7M
input tokens and 23.1M output tokens. That is **about $30.33 at API list prices; actual spend $0.** 16 calls came
back with an error (9 from ByteRover, 7 from Hindsight), and each system's own retry or next turn handled them.
**None were rate limits.**

## What changed since round 1, and why

**Hindsight.** Fully consolidated, its own answer (`reflect`) scored **73%**, inside the noise of round 1's 77%. It
is the best memory product in this round and second overall, behind the plain vault control (78%).
- **Consolidation did not lift the score.** Round 1 graded Hindsight at about 6% consolidated. This round waited
  6.6 hours for 100% (10,659 observations), and the score landed in the same place.
- **What 100% consolidation costs.** It cost 629 more LLM calls and roughly doubled Hindsight's processing cost
  ($8.66 for the corpus, about $116/mo at API prices for chat alone). Each answer took a median 43 seconds.
- **Out-of-the-box auto-recall scored 11%,** and the reason is a timing cap, not missing memories. On the first
  message of a new chat, the plugin waits at most 3 seconds for recall (`_PREFETCH_JOIN_SECONDS = 3.0`; its README
  documents this). Recall on this bank took a median 3.1 seconds, so 34 of 42 questions got no injected memory.
- **The cap is the whole story.** With `recall_sync: true` (the plugin's documented switch for recalling against
  the current message), all 42 got memory, recall took 3.5 s, and the score was **55%**.
- **Why recall plus a reader is lower than round 1's 70%.** The +tool arm scored 58%, inside the noise of
  `recall_sync`. It fell from 70% in round 1, while the own answer did not move. We did not isolate why. Two
  differences we can see: per-turn retains split facts finer than whole sessions did, and every memory's
  `mentioned_at` is the replay date, not the original date. Only facts whose text states a time got a real
  `occurred_start`.

**Honcho.** It fell from **77%** to 47% (+ search tool), 26% (dialectic) and 0% (auto-recall).
- **Auto-recall is a timing cap, like Hindsight's.** On the first turn of a new chat, the plugin waits at most 2.0 s
  for the dialectic, which took a median 5.7 s here. The injected context was empty for all 42 questions.
- **The dialectic answer comes with a caveat.** In the ask window, Honcho's own logs show its dialectic agent made
  no tool calls on 80 of 84 calls. 22 of its 42 answers say its search tools were unavailable or failed. The tools
  worked when they were called. The model mostly chose to answer from pre-fetched observations. Our proxy supports
  tool calls through a JSON schema rather than native tool use, so this number may understate Honcho's dialectic.
- **The search-tool arm (47%) is the fairest Honcho number here.** We have not found why it is 30 points below round
  1's whole-session load.

**Memanto** fell from 69% to 46% (its own answer: 58%). **Mem0** fell from 60% to 37–39%.
- Both now learn from one turn at a time, after their own filters (Memanto's capture thresholds, Mem0's fact
  extractor), instead of from whole sessions.
- We think that's the cause but did not test it separately.

**ByteRover** went from 23% to 7% (auto-recall) and 19% (+ `brv_query`).
- It was also the slowest and costliest to feed: 4,407 LLM calls and nearly 7 hours of ingest for 814 turns.
- **No Node 26 crash.** Round 1 hit Node 26 crashes, and we expected them again. They did not happen this time:
  0 crashes in 9 hours (`brv` 3.16.1, Node 26.13.1).

**OpenViking** rose from 37% to 53%, but only with its `viking_search` tool, which round 2 didn't use. Its
auto-recall alone scored 26%.

**Mnemoteca** fell from 62% to 53% when an agent chose what to save, instead of saving whole sessions.

**Unchanged (within noise):**
- The vault (78%), plain Markdown plus ripgrep (68%), `session_search` (66% and 72%), Mnemosyne tuned (51%) and
  Limbic (15–18%).
- Mnemosyne at its defaults still scores 0, because it only recalls within the current session.
- `session_search` as a real install stores it fell from 38% to 27%. Kanban work is hidden from it, and the old
  memory-tool notes aren't in the session store.

## Caveats

- **One user, 42 questions.** Differences under about 7 points are noise.
- **Replay clock.** The replay did not fake the clock. Systems saw the replay time, and the real date is in each
  turn's text (`[YYYY-MM-DD HH:MM]`). Every system got the same input in the same order.
- **Proxy tool calls.** Tool-calling systems ran through a proxy that turns tool use into JSON-schema output. It
  worked for Hindsight's `reflect` and the readers. Honcho's dialectic mostly didn't use its tools (see above).
- **Mnemosyne's consolidation** was forced with one `mnemosyne_sleep` call. That is a non-default step standing in
  for consolidation that would otherwise happen over days.
- **Hand overrides: 3.** All three are question K02, raised from wrong/made-up to partial: Hindsight +tool, Hindsight
  `reflect` and Limbic +tool. Each named the right migration and the backup taken first. 19 other arms gave the same
  content and were graded partial by the judge. They are listed in
  [`round3_grades_by_question.json`](round3_grades_by_question.json).
- **Systems that didn't run:** none. Every system ran to completion.

## Non-default settings

| System | Non-default settings (everything else at plugin defaults) |
|---|---|
| All | LLM = Claude Haiku via the local subscription proxy; isolated `HERMES_HOME`; built-in memory and user profile off so only the system under test is in context |
| Hindsight | `mode: local_embedded` (docs' local mode; cloud not allowed here), `idle_timeout: 0`, `timeout: 600`, separate daemon profile; extra arm with `recall_sync: true` |
| Honcho | Self-hosted server 3.8.0 (docker, own ports); `DERIVER_WORKERS=3`; local Ollama embeddings; plugin defaults (auto-recall on, dialectic level medium, cadence 2) |
| Mem0 | OSS mode set up with the plugin's own setup command: Haiku LLM, local Ollama `nomic-embed-text` embedder, local Qdrant |
| Memanto | On-prem server (docker) with local Ollama embeddings; `moorcheh-client` installed by hand (the plugin needs it on-prem) |
| Mnemosyne tuned | `MNEMOSYNE_CROSS_SESSION=1`, `MNEMOSYNE_DEFAULT_SCOPE=global`, `MNEMOSYNE_SYNC_ROLES=user,assistant` (round 2's setting); both variants: one forced `mnemosyne_sleep` |
| OpenViking | Local server 0.5.8 (round 2's config), fresh data; Hermes at the OpenViking plugin's CI pin |
| ByteRover | `brv` provider openai-compatible pointed at the proxy; separate `brv` daemon |
| session_search | "limit 8, full sessions" = `limit: 8`, full-session detail (round 2's variant) |
| Mnemoteca | No plugin: AGENTS.md workflow with an agent choosing what to save |

The harness is in [`bakeoff/`](../bakeoff/): `replay.py` (memory providers), `replay_store.py` (session store,
`session_search` and vault-memory), `replay_md.py` (Markdown + ripgrep) and `replay_mnemoteca.py`. The scorecard
is [`round3_scorecard.json`](round3_scorecard.json).
