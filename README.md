# hermes-vault-memory

A memory bake-off for the [Hermes agent](https://github.com/NousResearch/hermes-agent), and the plugin that came
out of it.

**The finding (round 3):** on 42 frozen questions about one user's real month of agent work, a folder of
Markdown session notes with a local full-text index scored **78%**. The best memory product, Hindsight, scored
**73%** with its own `reflect` answer, after its background consolidation had finished completely. The folder
costs $0, runs no server and answers in milliseconds. No memory at all scored 0%.

Round 3 ([report/ROUND3.md](report/ROUND3.md)) answers two criticisms of the earlier rounds:
- **How memory was fed.** Every chat was replayed turn by turn through each system's real Hermes plugin hooks,
  instead of saving whole sessions at once.
- **Unfinished processing.** Every system finished its background processing before any question was asked.
  Hindsight was graded at 100% consolidated, not 6%.

Earlier write-ups: [round 1](REPORT.md) and [round 2](report/ROUND2.md).

**Round 4** ([report/ROUND4.md](report/ROUND4.md)) adds the systems readers asked for: agentsview, agentmemory,
claude-mem, graphify, YantrikDB, OpenViking with local retrieval models, and Hindsight on local models. It also adds
a scale test at about 54× the corpus. Nothing new beat the vault: agentsview (66%) and graphify stacked on the vault
(70%) tied with it. At 54× the vault, ripgrep and agentsview held their scores, but ripgrep slowed to 7 s per query.
Hindsight on local models could not run in time on a 24 GB Mac.

**Round 5** ([report/ROUND5.md](report/ROUND5.md)) adds Holographic (Hermes's former built-in provider), Uteke and
Brutha Solo. Nothing beat the vault (78%).
- **Brutha** came closest: 72% on imported markdown, but only after its tool reply was trimmed to the hits.
- **Holographic** stored almost nothing from a replay on defaults (0%). With every turn written through its own tool,
  it reached 65%.
- **Uteke** scored 60% storing each turn, then fell to 24% once 10× filler was added.

**Round 5b** ([report/ROUND5B.md](report/ROUND5B.md)) adds MemBukkit, which round 5 missed. Its own `memory_ask`
answer scored 68%, and 6 of 7 on changed facts, against the vault's 73% re-run in the same sandbox. Its
`memory_search` fed to the shared reader scored 62% on defaults and 73% with the BM25 lane and a longer distiller
window. Ingest is one Haiku call per session: 321 for this corpus.

**Round 6** ([report/ROUND6.md](report/ROUND6.md)) tests the critics' points. Every system was given the same
context budget. At 8,000 characters the vault drops from 77% to 68% and is still first; at 33,000 MemBukkit and
Holographic's tool tie it at 73%. The vault's lead over the best few systems is within the measured error bars (about
±11 points, not ±7). On 20 new paraphrased and "what is true now" questions, every system scored 30–58%; Hindsight's
`reflect` does best on paraphrases. A second judge (GPT) agrees with Haiku on 77% of labels (κ 0.71) and keeps the
rankings. On the public LongMemEval-S benchmark (500 questions, Haiku reader), the vault approach scored 79.0% QA,
`session_search` 78.2%. Brutha was left out by mistake and added in round 6c
([report/ROUND6C.md](report/ROUND6C.md)): 62% at 8,000 characters and 68% at 33,000, inside the vault's error bars.

**Round 6b** ([report/ROUND6B.md](report/ROUND6B.md)) asks whether the same history as an [OKF](https://github.com/open-knowledge-format/open-knowledge-format)
(Open Knowledge Format v0.3) bundle beats plain markdown, holding retrieval fixed. Wrapping the notes in OKF frontmatter
with `index.md`/`log.md` changed nothing (65.5% vs 64.5% at 33k, inside the noise). A Haiku-distilled OKF concept wiki
scored 60% (61% with the raw sessions added), `log.md` did not help changed facts, and navigating from the root
`index.md` instead of searching scored 19–32%. okf-agent-memory's own BM25 scored 54–56% on the same bundles.

**Round 6d** ([report/ROUND6D.md](report/ROUND6D.md)) runs Hindsight on local models (Gemma 3 12B and Gemma 4 E2B,
llama.cpp) on one rented cloud GPU, in the repo owner's own AWS account. Round 4 couldn't run this on a Mac.

- **Consolidation didn't finish within budget.** Hindsight 1.3.1 consolidates one operation at a time per bank, and
  2,786 and 7,030 facts were still waiting when the questions were asked.
- **`reflect` scored lower.** It scored 46% and 42%, against 73% on Haiku in round 3, with more made-up answers.
- **The plugin's observation-only default found almost nothing.** It scored 4–14%.
- **Recalling raw facts closed most of the gap.** With `recall_types` set to `observation,world,experience`, Gemma 3
  12B plus the recall tool scored 65%, inside the vault's error bars. The vault control re-ran at 73%.
- **Cost.** The GPU cost about $23 (estimated). The Haiku reader and judge still ran on the subscription.

**Round 7** ([report/ROUND7.md](report/ROUND7.md)) asks whether memory changes what the agent *does*: applying real
corrections to new situations, following the instruction that replaced an old one, handling contradictory records, and
forgetting on request. The questions were frozen and hashed before any run.

- **Memory changes decisions.** With no memory the reader scored 42% on 24 decision items. Every memory system scored
  73–96%, and every paired interval excludes zero. The memory systems tie with each other at this sample size.
- **Misses came from retrieval or decision, almost never storage.** Stale actions were at most 2 of 8 per arm.
- **Every memory system has a delete API, and no deleted fact leaked into an answer.** But only Holographic and
  MemBukkit left no bytes on disk. Uteke's forget is soft. A vault-note delete leaves the fact in the Hermes session
  DB.
- **Mnemoteca in agent mode** scored 88%, at a saving cost of 971 Haiku calls and 4.5M tokens, against the vault's zero.

**What it cost us: $0.** Every LLM call in the test (ingest, consolidation, recall, answering and judging) ran on
Claude Haiku through a Claude subscription, via the Claude Agent SDK runtime behind a small local proxy. The dollar
column below is the **API-equivalent** cost: what you would pay if you are *not* on a subscription and call the
Anthropic API instead.

| System (round 3, best arm) | Score | Made-up answers | Recall p50 | API-equivalent $/mo (no subscription) | Round 1 | Runs |
|---|---|---|---|---|---|---|
| Markdown vault + SQLite FTS5/BM25 | 78% | 0 | 3 ms | $0 | 76–78% | nothing |
| Hindsight (`reflect`, fully consolidated) | 73% | 0 | 43 s | $116–932 | 77% | daemon + Postgres |
| Hermes built-in `session_search` | 66–72% ¹ | 0 | 14–32 ms | $0 | 62–70% (r2) | nothing (built in) |
| vault-memory plugin (`vault_search` defaults) | 69% | 0 | 5 ms | $0 | – | plugin |
| Plain .md + ripgrep | 68% | 0 | 0.18 s | $0 | 70% | nothing |
| Memanto (own answer) | 58% | 0 | 4.1 s | $0 | 69% | 2 containers |
| Mnemoteca (agent chooses what to save) | 53% | 0 | 0.73 s | $11–87 | 62% (r2) | CLI + local model |
| OpenViking (+ `viking_search`) | 53% | 0 | 0.54 s | $12–93 | 37% (r2) | Python server |
| Mnemosyne (configured, + tool) | 51% ² | 0 | 0.11 s | $8–63 | 51% (r2) | plugin + local model |
| Honcho (+ `honcho_search`) | 47% ³ | 0 | 2.2 s | $18–147 | 77% | 5 containers |
| Mem0 (+ `mem0_search`) | 39% | 0 | 0.15 s | $13–103 | 60% | library |
| ByteRover (+ `brv_query`) | 19% | 0 | 2.5 s | $160–1,280 | 23% | Node daemon |
| Limbic (+ tool) | 18% | 0 | 0.78 s | $0 | 24% | plugin + models |
| No memory | 0% | 0 | – | $0 | 1% | – |

One user, 42 questions. The 95% interval on one score is about ±11 points (bootstrap, [round 6](report/ROUND6.md#item-5-real-error-bars)). Every row refused all 5 trick questions. See the caveats in each
report.

¹ 66% at the tool's defaults, 72% asking for 8 full sessions. Stored the way a real install stores it (Kanban
sessions hidden, no old memory notes), it scored 27%.
² 0% with its default config, which only recalls within the current session.
³ Honcho's out-of-the-box auto-recall injected nothing on the first turn of a new chat: the plugin waits 2 s and
the dialectic took 5.7 s. Hindsight's default auto-recall hit the same kind of cap (3 s), scoring 11%, or 55% with
`recall_sync: true`. Details are in ROUND3.md.

**About the cost column.** We paid $0 extra. Round 3 made 14,244 Haiku calls, which would have cost about $30 at
API list prices. Rounds 1 and 2 made about 5,100, about $14. All of them went through a Claude subscription using
the Claude Agent SDK runtime (the headless Claude Code CLI), exposed to the memory systems as an OpenAI- and
Anthropic-compatible endpoint on 127.0.0.1 ([`bakeoff/sdk_proxy.py`](bakeoff/sdk_proxy.py)).
- **What the $/mo figures mean.** They are what saving and consolidating would cost at Haiku API list prices
  *without* a subscription, at this user's volume: about 4M tokens a month of chat (the low end of each range) plus
  28M of Kanban work (the high end).
- **Prices used:** $0.10/M input, $0.20/M cache write, $0.01/M cache read and $0.50/M output, as billed in the
  Claude CLI's own cost report.
- **$0 either way:** the vault, plain files, Memanto (except its own-answer feature), Limbic and no memory use no
  LLM to save.
- **Check your terms first.** If you route background work like this through your own subscription, check its
  terms and usage limits. A memory system's ingest can make thousands of calls a day.

## What's in the repo

| Path | What it is |
|---|---|
| [`REPORT.md`](REPORT.md) | Results, method, caveats and tradeoffs: plain files vs Obsidian, vault vs Honcho vs hybrid, summaries vs full sessions |
| [`report/`](report/) | Scrubbed questions and gold answers; every grade per system per question ID; [round 2](report/ROUND2.md), [round 3](report/ROUND3.md), [round 4](report/ROUND4.md), [round 5](report/ROUND5.md), [round 5b](report/ROUND5B.md), [round 6](report/ROUND6.md), [round 6b](report/ROUND6B.md), [round 6d](report/ROUND6D.md) and [round 7](report/ROUND7.md) write-ups, grades and scorecards |
| `__init__.py`, `plugin.yaml`, [`vault_memory/`](vault_memory/), [`skills/`](skills/) | The **vault-memory** Hermes plugin |
| [`templates/cron/`](templates/cron/) | Optional nightly digest and morning brief prompts |
| [`bakeoff/`](bakeoff/) | The harness, to rerun the bake-off on your own history (with an offline sample mode) |

## The vault-memory plugin

The plugin does three things:
- **Exports sessions.** Each finished Hermes chat or Kanban session becomes one Markdown note in a folder you
  choose: `<vault>/Sessions/YYYY/MM/YYYY-MM-DD-<title>-<id>.md`, with front matter for date, source, title and
  session id. Before writing, it removes injected memory blocks (Honcho/provider `<memory-context>`, plugin
  context, system notes), base64 payloads, compaction summaries and anything that looks like a credential.
- **Searches the vault.** It adds a `vault_search` tool: SQLite FTS5 with BM25 ranking (porter stemming, titles
  weighted 4×) over that folder only. The index updates incrementally, reindexing only files whose mtime or size
  changed. Results are the best-matching window of each note, with its path, date and score.
- **Supplies the rest.** A `vault_activity` tool lists one day's sessions and outcomes, for digests. There is
  also a `vault-memory` skill that tells the agent to search before answering questions about past work, plus
  a `hermes vault-memory` CLI and two automation blueprints.

It uses no LLM and no network, and needs nothing but the Python standard library, so it costs $0 to run with
or without a subscription. It reads Hermes's `state.db` read-only.

**It is not a memory provider,** so it works alongside whichever provider you use: Honcho, Mem0, Hindsight,
the built-in memory, or none. The provider gives the agent ambient context every turn. The vault gives it exact
recall when it asks. The report explains why that pairing works.

### Install

```bash
hermes plugins install roborick/hermes-vault-memory
hermes plugins enable vault-memory
hermes plugins config vault-memory        # optional: set the vault folder etc.
hermes vault-memory export --days 30      # optional: backfill the last 30 days
hermes vault-memory search "release checklist"
```

Restart Hermes (or start a new session) so the tools and skill load. After that, the plugin exports finished
sessions in the background every 15 minutes. You can turn that off with `auto_export: false` and run `hermes
vault-memory export` from cron or launchd instead.

### Configuration

Settings live under `plugins.entries.vault-memory.settings` in `config.yaml`. Each one can also be set with an
environment variable, `VAULT_MEMORY_<KEY>` in upper case.

| Key | Default | Meaning |
|---|---|---|
| `vault_path` | `vault` | Vault root (absolute, `~`, or relative to the Hermes home). Point it inside your Obsidian vault if you use one. |
| `sessions_folder` | `Sessions` | Folder in the vault for exported sessions |
| `exclude_sources` | `[cron, subagent, oneshot, tool]` | Session sources never exported (add `kanban` to skip worker sessions) |
| `exclude_globs` | `[]` | Vault-relative globs the index skips, e.g. `Private/*` |
| `extra_scrub_patterns` | `[]` | Extra regexes removed from transcripts before export |
| `quiet_minutes` | `10` | Idle time after which a session counts as finished (it is rewritten if it continues) |
| `export_window_days` | `2` | How far back each incremental export looks |
| `auto_export` / `auto_export_interval_minutes` | `true` / `15` | Background export from inside Hermes |
| `index_refresh_seconds` | `60` | How often `vault_search` checks for changed files |
| `timezone` | system local | IANA timezone for note dates and folders |
| `user_label` | `User` | How your turns are labelled in notes |
| `state_db` / `cache_dir` | `state.db` / `cache/vault-memory` | Relative to the Hermes home |

### Plain folder or Obsidian?

Either works, and the agent can't tell the difference. Obsidian adds a UI, phone sync and a graph for *you*.
If you sync the vault to a phone, consider leaving `Sessions/` out of Sync: it holds full transcripts.

### Nightly digest and morning brief (optional)

The `templates/cron/` prompts are also registered as blueprints (`/blueprint` → `vault-memory:nightly-digest`,
`vault-memory:morning-brief`). The digest is a short daily note that links to the raw sessions. It does not
replace them: the report found that summaries drop the exact IDs people ask about. These two jobs are the
only part that uses an LLM: they run on whatever model your Hermes cron jobs use, so they cost nothing extra
on a subscription and two short agent runs a day on a pay-as-you-go API.

### Development

```bash
uv venv && uv pip install pytest pyyaml ruff
.venv/bin/ruff check . && .venv/bin/pytest
```

CI runs the same commands on Python 3.11–3.13. The tests cover the scrubber, the indexer and search, the
exporter, plugin registration, and an offline end-to-end run of the bake-off harness on the sample corpus.

## Rerunning the bake-off

See [bakeoff/README.md](bakeoff/README.md). In short:
```bash
BAKEOFF_DRY_RUN=1 python -m bakeoff.build_corpus --sample   # offline plumbing check
python -m bakeoff.build_corpus --state-db ~/.hermes/state.db # your own history (keep it private)
python -m bakeoff.sdk_proxy   # optional: serve the LLM calls from your Claude subscription (check its terms)
```

## License

MIT. See [LICENSE](LICENSE).
