# hermes-vault-memory

A memory bake-off for the [Hermes agent](https://github.com/NousResearch/hermes-agent), and the plugin that came
out of it.

**The finding:** on 42 frozen questions about one user's real month of agent work, a folder of Markdown
session notes with a local full-text index scored **76–78%**. The best memory product, Honcho, scored **77%**.
The folder costs $0, runs no server and answers in milliseconds. Plain files searched with ripgrep scored
**70%**. No memory at all scored **1%**. Full write-up: **[REPORT.md](REPORT.md)**.

**What it cost us: $0.** Every LLM call in the test (ingest, recall, answering and judging) ran on Claude Haiku
through a Claude subscription, via the Claude Agent SDK runtime behind a small local proxy. The dollar column
below is the **API-equivalent** cost: what you would pay if you are *not* on a subscription and call the
Anthropic API instead.

| System | Score | Made-up answers | Recall p50 | API-equivalent $/mo (no subscription) | Runs |
|---|---|---|---|---|---|
| Markdown vault + SQLite FTS5/BM25 | 76–78% | 0–1 | 1–3 ms | $0 | nothing |
| Honcho (representation + search) | 77% | 0 | 5.9 s | $12–92 | 5 containers |
| Hindsight | 70–77% | 0–1 | 3.9 s | $78–624 | daemon + Postgres |
| Plain .md + ripgrep | 70% | 0 | 0.18 s | $0 | nothing |
| Hermes built-in `session_search` (round 2) | 62–70% ¹ | 0 | 14–30 ms | $0 | nothing (built in) |
| Memanto | 69% | 0 | 0.07 s | $0 | 2 containers |
| Mnemoteca (round 2) | 62% | 0 | 0.69 s | $0 | CLI + local model |
| Mem0 | 60% | 0 | 0.16 s | $10–77 | library |
| Mnemosyne (round 2) | 51% ² | 0 | 0.09 s | $0 | plugin + local model |
| OpenViking (round 2) | 37% | 0 | 0.12 s | $17–139 | Python server |
| Limbic | 24% | 0 | 0.04 s | $0 | plugin + models |
| ByteRover | 23% | 0 | 1.3 s | $75–596 | Node daemon |
| No memory | 1% | 0 | – | $0 | – |

±7 points of noise. One user, 42 questions. See the caveats in the report.

**Round 2** ([report/ROUND2.md](report/ROUND2.md)) added four systems on the same corpus and questions, and
reran the vault as a control (82%, inside the noise of round 1's 76–78%).
¹ 62% with the tool's defaults (3 sessions per call), 70% asking for 8. Stored the way a real install stores
it, where Kanban worker sessions are hidden from it, it scored 38%. ² 1% with its default config, which only
recalls within the current session; 51% with cross-session recall turned on.

**About the cost column.** We paid $0 extra: all of the roughly 5,100 Haiku calls went through a Claude
subscription using the Claude Agent SDK runtime (the headless Claude Code CLI), exposed to the memory systems
as an OpenAI- and Anthropic-compatible endpoint on 127.0.0.1 ([`bakeoff/sdk_proxy.py`](bakeoff/sdk_proxy.py)).
The $/mo figures are what the same memory work would cost at Haiku API list prices *without* a subscription,
at this user's volume (about 4M tokens a month of chat; the low end of each range) plus 28M of Kanban work
(the high end). Prices used: $0.10/M input, $0.20/M cache write, $0.01/M cache read and $0.50/M output, as
billed in the Claude CLI's own cost report. At those prices the whole test would have cost about $12.41
(round 2 added 1,078 more calls, about $1.99).
The vault, plain files, Memanto, Limbic and no-memory rows are $0 either way: they use no LLM to save or
recall. If you route background work like this through your own subscription, check its terms and usage
limits first; a memory system's ingest can make thousands of calls a day.

## What's in the repo

| Path | What it is |
|---|---|
| [`REPORT.md`](REPORT.md) | Results, method, caveats and tradeoffs: plain files vs Obsidian, vault vs Honcho vs hybrid, summaries vs full sessions |
| [`report/`](report/) | Scrubbed questions and gold answers; every grade per system per question ID; [round 2](report/ROUND2.md) write-up, grades and scorecard |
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
