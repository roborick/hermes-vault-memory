# Round 2: Hermes session_search, Mnemosyne, OpenViking and Mnemoteca

December 2026. Readers of round 1 asked about three more memory systems (Mnemosyne, OpenViking, Mnemoteca) and
one question kept coming up: "doesn't Hermes already have `session_search`?" This round tests all four the same
way round 1 did: the same 375-item corpus, the same 42 frozen questions (37 answerable, 5 trick), the same Haiku
reader, the same judge prompt and the same scoring. Round-1 results are unchanged; see [REPORT.md](../REPORT.md).
Every grade is in [`round2_grades_by_question.json`](round2_grades_by_question.json) and the aggregates are in
[`round2_scorecard.json`](round2_scorecard.json). Raw answers are not published (the corpus is private).


> **Round 6 note.** "About 7 points" was a rule of thumb. Measured by bootstrap, the 95% interval on one score is about ±11 points; paired gaps against the vault are tighter. Every arm's interval and paired test is in [ROUND6.md](ROUND6.md#item-5-real-error-bars).

## Findings

1. **The harness still reproduces.** The round-1 vault arm (Markdown + SQLite FTS5/BM25), rerun as a control,
   scored 82%, against 76–78% in round 1. That is +4 points, inside the ±7 noise band.
2. **Yes, Hermes has `session_search`, and it works: 62% with its defaults, 70% with a bigger window.** That is
   level with plain files + ripgrep (70%) and Memanto (69%), and 12–20 points under the vault. It needs nothing
   installed and no LLM. The gap is mostly how much text each call returns: the default returns 3 sessions
   (about 10k characters), and asking for 8 in full lifts it to 70%.
3. **In a real install, `session_search` can't see Kanban work.** It hides Kanban worker sessions by design, and
   notes from other tools were never in the session store. Stored that way, it scored 38%. Kanban outcome
   questions dropped to 19%. If your agent does most of its work in Kanban, as this user's does, that is the
   number that applies to you.
4. **Mnemoteca: 62%,** level with `session_search`'s default. It is a local CLI with hybrid search, no LLM and no
   server. It returns short chunks (about 2.7k characters per query), which hurt "why" questions (decisions 36%).
5. **Mnemosyne: 1% out of the box, 51% once configured.** By default its recall is scoped to the current session,
   so a new chat cannot see anything saved in earlier ones. With its documented cross-session settings
   (`cross_session=1`, `default_scope=global`) and both sides of the conversation saved, it scored 51%.
6. **OpenViking: 37%,** and the most expensive to run (about $17/mo chat-only, $139/mo with Kanban, at API prices).
   It extracts memories with an LLM when a session ends, so exact IDs often don't survive. That is the same
   pattern as Mem0, Limbic and ByteRover in round 1.
7. **No system invented an answer to a trick question.** All eight setups refused all 5.

## Scorecard

Score = correct + ½ × partial over the 37 answerable questions. **±7 points of noise** (one question is 2.7
points). **Cost columns are API-equivalent.** We paid $0 extra: every LLM call ran on Claude Haiku through a Claude
subscription via the Claude Agent SDK runtime, the same local proxy as round 1. The $/mo columns are what saving
memories would cost at Haiku API list prices *without* a subscription, at this user's volume, using round 1's
formula and price table.

| System | Score | Fully right | Wrong / made-up | Abstain | Recall p50 / p95 | Ingest time | API-equiv. $/mo chat | API-equiv. $/mo chat + Kanban | Hermes plugin? |
|---|---|---|---|---|---|---|---|---|---|
| **Vault + FTS5/BM25** (round-1 control, rerun) | **82%** | 68% | 0 / 0 | 5/5 | 5 / 10 ms | 0.1 s | $0 | $0 | yes (this repo) |
| **Hermes `session_search`**, limit 8, full | **70%** | 51% | 1 / 0 | 5/5 | 30 / 42 ms | 2.3 s | $0 | $0 | built in |
| **Hermes `session_search`**, defaults (limit 3) | **62%** | 41% | 0 / 0 | 5/5 | 14 / 19 ms | 2.3 s | $0 | $0 | built in |
| **Mnemoteca** (default hybrid search) | **62%** | 46% | 2 / 0 | 5/5 | 0.69 / 0.76 s | 15 min | $0 | $0 | no, a CLI |
| **Mnemosyne**, cross-session + both roles | **51%** | 30% | 3 / 0 | 5/5 | 86 / 108 ms | 70 s | $0 | $0 | yes (catalog) |
| Hermes `session_search`, real-install store ¹ | 38% | 22% | 3 / 0 | 5/5 | 44 / 54 ms | 1.8 s | $0 | $0 | built in |
| **OpenViking** (local server) | **37%** | 24% | 7 ² / 0 | 5/5 | 0.12 / 0.48 s | 75 min | $17 | $139 | yes (catalog) |
| Mnemosyne, default config | 1% | 0% | 0 / 0 | 5/5 | 24 / 40 ms | 41 s | $0 | $0 | yes (catalog) |

¹ Kanban worker sessions stored with source `kanban` (which `session_search` hides) and the 164 notes from the
user's previous memory tool left out, as in a real Hermes session store. Limit 8, full detail.
² 6 wrong + 1 stale (an older value given for a fact that later changed).

Round 1 for comparison: Honcho 77%, Hindsight 70–77%, plain .md + ripgrep 70%, Memanto 69%, Mem0 60%, Limbic 24%,
ByteRover 23%, no memory 1%.

By question type:

| System | Standing rules (10) | Past decisions (7) | Kanban outcomes (13) | Facts that changed (7) |
|---|---|---|---|---|
| Vault + FTS (control) | 85% | 79% | 81% | 86% |
| `session_search`, limit 8 full | 70% | 71% | 62% | 86% |
| `session_search`, defaults | 60% | 64% | 62% | 64% |
| Mnemoteca | 70% | 36% | 69% | 64% |
| Mnemosyne, configured | 40% | 29% | 69% | 57% |
| `session_search`, real-install store | 40% | 79% | 19% | 29% |
| OpenViking | 50% | 21% | 42% | 21% |
| Mnemosyne, default | 0% | 0% | 4% | 0% |

**LLM use and footprint.**

| System | LLM calls to ingest 375 items | Tokens in / out (ingest) | LLM at recall | Disk for this corpus | What runs |
|---|---|---|---|---|---|
| Vault + FTS | 0 | – | none | ~5 MB | nothing |
| `session_search` | 0 | – | none | 10 MB (Hermes state DB) | nothing extra |
| Mnemoteca | 0 | – | none | 17 MB DB + 0.9 GB ONNX Runtime and model | nothing (CLI per call) |
| Mnemosyne | 0 ³ | – | none | 79–89 MB + local bge-small model | nothing (in-process) |
| OpenViking | 397 | 5.68M / 1.52M | none | 41 MB + 0.8 GB runtime + 48 MB embedder | Python server on 127.0.0.1 |

³ Mnemosyne's LLM was switched on (pointed at the local proxy) for the configured run, but it made no calls during
ingest or recall. It uses the LLM for its background "sleep" consolidation, which did not run in this test.

The reader (the same for everyone) made 42–44 calls per system: 34k–924k prompt tokens depending on how much
context the system handed it. Round 2 as a whole made 1,078 Haiku calls (9.05M prompt tokens, 1.61M output), which
at API list prices would be about **$1.99**. Actual cost: $0.

## "Doesn't Hermes already have session_search?"

It does, and it is a decent baseline: 62% with no setup, 70% if the agent asks for more results. Three things
keep it below a dedicated vault on this test:

- **Less text per call.** The default returns 3 sessions and trims them. The vault reads the best window of the
  top 8 notes. Most of the 8-point gain from limit 3 to limit 8 is simply more of the right text.
- **It only sees chat sessions.** Kanban worker sessions, subagents and tool sessions are hidden from it on
  purpose, and anything that never was a Hermes session (notes, docs) isn't there at all. Stored that way, the
  score fell to 38%, and Kanban outcome questions went from 62% to 19%. Past-decision questions held up (79%),
  because those were mostly made in chat.
- **AND-first matching.** It ANDs the query terms and only falls back to OR when nothing matches. BM25 over
  every term ranks partial matches instead.

So if your history is mostly chat and your agent writes good queries, `session_search` is fine. If a lot happens
in Kanban workers, or you want notes and docs in the same search, export them to files and index those.

## How each system was run

All four ran on this machine only, each in its own throwaway home directory. None of them touched the live Hermes
profile. Every LLM call went to the local subscription proxy on 127.0.0.1.

- **Hermes `session_search`.** The corpus was written into a fresh Hermes state DB through Hermes' own persistence
  API (episodes of one session merged back into one session, one message per turn). Each question called
  `tools.session_search_tool.session_search(query=...)` directly with the same keyword query the vault gets. Its
  JSON result went to the reader. Adapter: `bakeoff/adapters/hermes_session_search.py`.
- **Mnemosyne** (catalog entry pinned to `7106311`; `mnemosyne-hermes 0.7.7`, `mnemosyne-memory 4.0.0`). It was
  driven through its Hermes memory-provider interface: `initialize`, then `sync_turn` for each turn, one session
  per corpus session. Recall = its automatic prefetch + the `mnemosyne_recall` tool result. Modality/media off.
  Apart from installing its packages, its only network use was downloading the bge-small embedding model from
  Hugging Face.
  Adapter: `bakeoff/adapters/mnemosyne.py`.
- **OpenViking** (catalog entry pinned to `e855796`, plugin 2.1.2, server `openviking 0.5.8`). The plugin was
  loaded through Hermes' plugin loader and driven like Mnemosyne, with `on_session_end` committing each session.
  The server's extraction LLM was the local proxy (Haiku), with a dummy API key in an isolated Hermes home. Its
  only network use was downloading the server packages and its embedding model. The server listened on 127.0.0.1
  only and was stopped afterwards. Adapter: `bakeoff/adapters/openviking.py`.
- **Mnemoteca** (`v0.3.4` release binary for macOS arm64, checksum verified). It is a standalone CLI, not a Hermes
  plugin; an agent would call it from the shell. Each corpus session became one Markdown file (a heading per turn)
  added with `add --file`, which chunks by heading. Recall = `search -f json <question>` at default settings. Its
  only network use was the first-run download of ONNX Runtime and the Jina v5 nano embedding model.
  Adapter: `bakeoff/adapters/mnemoteca.py`.

To save time, the reader calls for each system ran 3 at a time (`bakeoff/parallel.py`). Recall calls still ran one
at a time, so the latency numbers are clean.

## Install friction

| System | Install | Ran cleanly? |
|---|---|---|
| `session_search` | Nothing to install. | Yes. |
| Mnemoteca | Download one release binary. `setup` fetches about 0.9 GB of runtime and model. | Mostly. Our first full ingest crashed in the harness on a non-UTF-8 byte in Mnemoteca's output (our bug, fixed by decoding with replacement); the rerun was clean. |
| Mnemosyne | `pip install`; downloads a small embedding model on first use. | Yes, but the defaults make it look broken: recall is per-session until you set `MNEMOSYNE_CROSS_SESSION=1` and `MNEMOSYNE_DEFAULT_SCOPE=global`. It also saves only your side of the conversation unless you set `MNEMOSYNE_SYNC_ROLES=user,assistant`. |
| OpenViking | Hard. See below. | Ran, after three workarounds. |

OpenViking needed three workarounds:

1. **Interactive setup.** `hermes memory setup openviking` is an interactive terminal menu, so it can't run
   headless. We answered its two menus (Personal Agent, Quick Local) in code and let the rest of the setup run as
   written.
2. **Quick Local failed to install.** On Hermes' Python 3.14 runtime, the plugin pins `litellm==1.83.7`, but the
   only matching server, `openviking 0.5.8`, needs `litellm 1.103.10`, so the install could not be resolved. We
   built the same runtime by hand in a Python 3.13 virtualenv: `openviking[local-embed]==0.5.8` plus the
   plugin's hash-pinned `llama-cpp-python` wheel. We generated the server config with the plugin's own code and
   started the server on 127.0.0.1.
3. **The plugin didn't load on current Hermes.** The pinned plugin imports `agent.message_content`, which current
   Hermes no longer has. We ran it against the Hermes commit that OpenViking's own CI pins (`db44c46`).

Because the server was started by hand, `hermes openviking local stop` refused to stop it ("cannot verify the
server process"), so we stopped it with a plain `kill` and confirmed that nothing was left listening.

## Caveats

- **One user, 42 questions, ±7 points.** The vault control moved +4 points between runs with the same code. Treat
  gaps under about 7 points as ties: `session_search` at limit 8, ripgrep and Memanto are tied, and so are
  `session_search`'s default and Mnemoteca.
- **Context size matters.** The reader saw about 33k characters per question from the vault, 44k from
  `session_search` at limit 8, 10k at its default, 12k from OpenViking, 7k from configured Mnemosyne and 2.7k from
  Mnemoteca. We ran every system at its defaults apart from the variants listed. Mnemoteca with more results per
  query would likely score higher. We didn't tune it, just as we didn't tune any round-1 system.
- **No hand overrides.** Round 1 changed 3 grades by hand after spot checks. In round 2 we read a random sample of
  10 grades and changed none, so the judge's labels stand as given.
- **OpenViking's monthly cost** uses round 1's formula: ingest cost per corpus token × this user's monthly tokens ×
  1.25. Its recall made no LLM calls.
- **Mnemosyne's consolidation didn't run.** Its background "sleep" step may change what it recalls over time.
  The scores here are for what it recalls straight after ingest, like every other system.
