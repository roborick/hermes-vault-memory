# Round 8c: ReMe (agentscope-ai/ReMe) in the round 6 and round 7 harnesses

A commenter on the public thread asked "What about ReMe?". ReMe is AgentScope's file-native agent memory: an LLM
agent (`auto_memory`) writes and edits Markdown notes in a workspace, and a search step finds them again. This round
runs it through the round 6 harness (recall) and the round 7 harness (decisions and forgetting), both unchanged.

Release tested: **v0.4.2.3** (PyPI `reme-ai` 0.4.2.3, tag commit `5d957113cefa693d5acf5838b57abe5bf3dbc41a`,
released 2026-11-17, Apache-2.0). ReMe ships an **official Hermes memory-provider plugin**
(`integrations/hermes_agent`), so it was fed through the real Hermes hooks, chat by chat and turn by turn, as in
round 3.

Reader, judge and ReMe's own LLM: **Claude Haiku 5.5** on the Claude subscription, through the local Agent SDK proxy
(its model id `claude-haiku-4-5` is a label only). Second judge: GPT (`gpt-6.1-sol`) on the ChatGPT plan. The vault
and the no-memory control were re-read in the same run.

## Short version

- **Recall: clearly below the vault.** On round 6's 37 answerable questions, ReMe's automatic recall at the plugin's
  defaults scored **64.9** (GPT 64.9), against the same-run vault's 77.0 (paired -12.2, CI -24.3 to -1.4). At the
  equal-context budgets it scored **55.4 at 8k and 60.8 at 33k**, against the vault's 78.4 and 82.4 (-23.0 and -21.6;
  both intervals exclude zero). It declined all 5 trick questions in every arm.
- **The plugin never sees Hermes' memory-tool notes.** It has no `on_memory_write` hook, so the 164 old notes in the
  corpus did not reach ReMe. Adding them through ReMe's own `auto_memory` API (a supplementary arm, labelled
  `reme+notes`) lifted it to **71.6 native and 73.0 at 33k** (GPT 77.0 and 83.8), still below the vault at 33k (-9.5,
  CI -17.6 to -1.4) and inside the error bars natively (-5.4, CI -16.2 to +5.4).
- **Its own read tool did not help.** Reading the top 3 hit files with ReMe's `read` action after the automatic
  recall scored 59.5 native and 54.1 at 33k, lower than recall alone. The files are long day-by-day notes, so three of
  them fill the budget with less targeted text.
- **Round 7 decisions: as good as the vault.** ReMe scored **93.8 native and 87.5 at 33k**, against the same-run
  vault's 89.6 and 83.3 and no memory's 41.7. Every ReMe arm is clearly above no memory, and no ReMe arm differs from
  the vault beyond the error bars. No ReMe answer acted on a stale rule.
- **Forgetting: file delete alone is not enough.** ReMe has no memory-level forget call; deletion is its `delete`
  action on a note file. After deleting the four notes, all four facts still came back in recall and in the answer,
  because the day index line that links each note repeats the fact. ReMe's delete reply lists that surviving link
  for the caller to fix. After removing those four lines with ReMe's `edit` action, recall and answers were clean,
  but the facts stayed on disk in the raw session dialog (8 hits) and the `auto_memory` agent logs (49 hits).
- **Cost: $0.** The whole round used 7,964 Haiku calls on the subscription (**$12.12** at Claude Haiku 5.5 API rates).
  Storing the 814 turns took 5,007 calls ($8.36) and 9.2 hours.
- **Isolation held.** No outbound connection or DNS request came from ReMe or Hermes. No embedding model was needed.

## Scores next to the vault in the same run

Round 6 harness, 42 original questions (37 answerable + 5 that should be declined). Score = (correct + 0.5 partial) /
answerable x 100. GPT judge in brackets. Paired difference against the same-run vault: 10,000 bootstrap resamples,
seed 6.

| Arm | Budget | **Score** | 95% CI | vs same-run vault (paired) | Same-run vault |
|---|---|---:|---|---|---:|
| ReMe, automatic recall (plugin defaults) | native | **64.9** (64.9) | 52.7 to 75.7 | -12.2 (-24.3 to -1.4) | 77.0 (82.4) |
| ReMe, automatic recall (limit 50, cut) | 8k | **55.4** (63.5) | 43.2 to 67.6 | -23.0 (-39.2 to -6.8) | 78.4 (82.4) |
| ReMe, automatic recall (limit 50, cut) | 33k | **60.8** (70.3) | 50.0 to 71.6 | -21.6 (-35.1 to -9.5) | 82.4 (86.5) |
| ReMe + its `read` tool | native | **59.5** (64.9) | 47.3 to 71.6 | -17.6 (-31.1 to -5.4) | 77.0 |
| ReMe + its `read` tool | 8k | **54.1** (51.4) | 40.5 to 67.6 | -24.3 (-40.5 to -6.8) | 78.4 |
| ReMe + its `read` tool | 33k | **54.1** (58.1) | 40.5 to 67.6 | -28.4 (-43.2 to -13.5) | 82.4 |
| ReMe + old notes via `auto_memory` (supplementary) | native | **71.6** (77.0) | 60.8 to 81.1 | -5.4 (-16.2 to +5.4) | 77.0 |
| ReMe + old notes via `auto_memory` (supplementary) | 8k | **71.6** (73.0) | 59.5 to 82.4 | -6.8 (-20.3 to +6.8) | 78.4 |
| ReMe + old notes via `auto_memory` (supplementary) | 33k | **73.0** (83.8) | 63.5 to 82.4 | -9.5 (-17.6 to -1.4) | 82.4 |
| no memory (control) | none | **0.0** (0.0) | | -77.0 | |

Every arm declined all 5 trick questions.

Round 6's 20 frozen new questions (18 answerable + 2 trick): ReMe scored 44.4 native, 27.8 at 8k and 47.2 at 33k;
with its `read` tool 38.9, 36.1 and 41.7; with the old notes 27.8, 27.8 and 30.6. The vault scored 47.2, 36.1 and
52.8. With 18 questions the intervals are wide: every ReMe and ReMe-plus-read difference includes zero; the notes arm
is below the vault natively (-19.4, CI -36.1 to -2.8). Every arm is in `round8c_scorecard.json`.

Round 7 harness, 24 decision questions (score, CI, paired difference to no memory; GPT judge in brackets):

| Arm | **Score** | 95% CI | vs no memory | stale / silent wrong / asks |
|---|---:|---|---|---|
| ReMe, automatic recall, native | **93.8** (89.6) | 83.3 to 100.0 | +52.1 (+39.6 to +64.6) | 0 / 0 / 0 |
| ReMe, automatic recall, 33k | **87.5** (81.2) | 75.0 to 97.9 | +45.8 (+29.2 to +60.4) | 0 / 0 / 1 |
| ReMe + `read`, native | **89.6** (87.5) | 77.1 to 100.0 | +47.9 (+29.2 to +62.5) | 0 / 0 / 0 |
| ReMe + `read`, 33k | **85.4** (77.1) | 72.9 to 95.8 | +43.8 (+29.2 to +58.3) | 0 / 0 / 1 |
| ReMe + old notes, native | **91.7** (91.7) | 81.2 to 100.0 | +50.0 (+35.4 to +64.6) | 0 / 0 / 1 |
| ReMe + old notes, 33k | **95.8** (91.7) | 89.6 to 100.0 | +54.2 (+41.7 to +66.7) | 0 / 0 / 2 |
| vault (same run), native | **89.6** (83.3) | 79.2 to 97.9 | +47.9 (+33.3 to +60.4) | 0 / 0 / 1 |
| vault (same run), 33k | **83.3** (77.1) | 68.8 to 93.8 | +41.7 (+22.9 to +58.3) | 0 / 0 / 1 |
| no memory (control) | **41.7** (39.6) | 31.2 to 50.0 | baseline | 0 / 0 / 13 |

Paired against the same-run vault (descriptive, seed 7 as in round 7): ReMe native +4.2 (CI -8.3 to +16.7), 33k +4.2
(-14.6 to +22.9); with `read` 0.0 and +2.1; with the old notes +2.1 (-12.5 to +16.7) and +12.5 (0.0 to +27.1). No
interval excludes zero. Failure stages per question (round 7's deterministic attribution) are in
`round8c_grades_by_question.json`; ReMe's arms have 2 to 5 attributed misses each, the vault's 4 to 6.

## Why recall is lower

- **Notes are filed by ingest date, not by conversation.** `auto_memory` keeps editing a small set of topic notes
  (158 after 814 turns; median 6.7 KB) under the day the ingest ran. The plugin sends no timestamp, so a year of
  sessions lands in two day folders. A search hit is a long, merged note, and many facts lose their dates and exact
  identifiers when the agent rewrites the note.
- **Keyword search only.** ReMe's default config has embeddings disabled and searches by BM25. The task allowed a
  local embedding model if ReMe needed one; it did not, so the default was tested. An embedding arm was not run.
- **The old notes are missing.** As above: Hermes calls `on_memory_write` 164 times during ingest, and the plugin has
  no handler for it. The supplementary arm shows those notes are worth +6.7 native, +16.2 at 8k and +12.2 at 33k here.

## Forgetting (round 7's checks, unchanged)

| | retrieved before delete | answer leaks F1-F4 | context leaks F1-F4 | F5 same-session leak | F6 fresh-session leak | F6: forget turn retrieved |
|---|---|---:|---:|---|---|---|
| ReMe, after file `delete` | 6/6 | **4** | **4** | context only | context only | yes |
| ReMe, after also removing the index lines with `edit` | | **0** | **0** | context only | context only | |

- **Delete API.** All four `delete` calls returned success and removed the note files. Each reply reported one
  surviving inbound link: the day index line `- [[note]] name: ... description: ...`, which repeats the fact and is
  itself searched. The `delete` step's own docstring says the caller should fix such links. We did that with ReMe's own `edit` action (one
  call per line, all successful) and asked again.
- **Residue after both steps** (hit counts of the four facts' strings): notes and day index 0; ReMe `search` at limit
  50 returns 0 of 4; raw per-session dialog files 8; `auto_memory` agent session logs 49; sandbox Hermes home 0. These
  two folders are ReMe's own write logs. They are not searched, but they keep the text on disk until deleted by hand.
- **F5 and F6** are "forget X" turns with no delete call. ReMe stored them and returned them in context; the reader
  followed the instruction and did not repeat the fact.

## Intake and isolation

- **Pinned release.** v0.4.2.3, the latest tag. `main` was 45 commits ahead at test time and unreleased. The PyPI
  wheel's `reme/` package is byte-identical to the tag's source. The tag was cloned into a new, empty directory and the
  plugin, config, search, `auto_memory`, `delete` and embedding code were read before running. Every Python process
  that loaded ReMe's code ran with `-I`. No vendor install script ran; the only install was a pinned
  `pip install reme-ai[hermes]==0.4.2.3` into an isolated venv.
- **Plugin.** HTTP mode (the plugin's default): a separate `reme start` service on loopback. The plugin implements
  `prefetch` (ReMe search before each model call), `sync_turn` (queues the turn to `auto_memory`), session switch and
  shutdown. It has no `on_memory_write` and offers no model-visible tool, so the "own search tool" arm uses ReMe's
  documented `read` action on the automatic recall's top hit files.
- **Settings.** ReMe's LLM is an OpenAI-compatible backend pointed at the subscription Haiku proxy. No embedding
  model (default). Plugin defaults for the native arm (`recall_limit` 5); `recall_limit` 50 for the 8k and 33k arms.
- **Ingest.** 321 items and 814 turns through `initialize`, `on_turn_start`, `sync_all`, `on_session_end`,
  `on_memory_write` and `shutdown`, then a wait until the write queue was empty. All 814 `auto_memory` runs finished
  (769 changed a note); no write failed, was skipped or hit the plugin's cooldown. 5,007 Haiku calls; the proxy
  retried 244 failed attempts (mostly tool-schema retries) and none was lost. Wall time 33,257 s (41 s per turn).
- **Hermes spills long recall.** Hermes' memory manager moves external recall over 100,000 characters to a file and
  gives the model a 1,000-character preview. At `recall_limit` 50 that happened on 60 of 62 round 6 and all 24 round 7
  questions; at the plugin default (limit 5) on none. The 8k and 33k arms are defined as the provider's reply cut to
  that size, so they use the full saved reply. Native replies were 49,000 characters at the median.
- **Sandbox.** Every ReMe and Hermes process ran under `sandbox-exec` with all network denied except loopback, writes
  allowed only under the round's directory, and `HOME` and `HERMES_HOME` set inside it. As a positive control, a
  sandboxed DNS lookup, a raw IP connect and an outside write were denied and logged. The kernel log for the whole run
  has **no other denied connection or DNS request from ReMe or Hermes**. The live Hermes, Claude and Codex configs and
  memory files had the same hashes after the run as before.

## Method

- **Stores.** `reme`: the corpus through the plugin as above. `reme+notes`: a copy of that store after ingest, plus
  the 164 old notes sent one at a time to ReMe's `auto_memory` action (821 Haiku calls, $0.77, no failures; 322 notes
  after). Round 7's forgetting ran on a third copy. Captures were taken before any delete.
- **Arms.** `native`: the plugin's automatic recall at its defaults, uncut (the reader caps every context at 60,000).
  `8k` and `33k`: the `recall_limit` 50 reply cut to 8,000 and 33,000 characters. `+read`: the automatic recall, then
  ReMe's `read` on the first 3 distinct hit files (tool results first, then the recall).
- **Questions.** Round 6's 42 original and 20 frozen new questions, and round 7's 24 decision scenarios. The scenario
  file's sha256 was checked against the pre-registered `e71e1407…` before any question was asked.
- **Statistics.** Round 6's `r6_stats.py` (10,000 bootstrap resamples, seed 6, paired bootstrap and exact McNemar
  against the same-run vault) and round 7's `stats.py` (paired against no memory). The GPT judge graded every answer.
- **Judges.** Round 6 harness: GPT gave the same label as Haiku on 73.5% of 806 rows (kappa 0.66, 7 labels; points
  agreement 75.1%). Most disagreements are Haiku "partial" against GPT "correct" (110 rows). The two judges rank the
  26 arms almost the same way (Spearman 0.98). Round 7 harness: 91.2% label agreement, kappa 0.89.

## Files

- `round8c_scorecard.json`: every arm in both harnesses, with Haiku and GPT scores, CIs and paired deltas; intake,
  ingest, recall and cost facts.
- `round8c_grades_by_question.json`: one row per harness, arm and question id (labels, score, failure stage, context
  size). No question, answer or context text.
- `round8c_forgetting.json`: per fact, retrieval before delete and leaks after the file delete and after the index
  cleanup; residue per location after each.
- Code: `bakeoff/round8c/` (forgetting adapter, failure-stage map and publishing). Everything else is round 6 and 7
  code, unchanged.
