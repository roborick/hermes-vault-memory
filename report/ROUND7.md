# Round 7: does memory change what the agent does?

> **Model label corrected 2026-12-09.** This report first named the reader and judge `claude-haiku-4-5`. That is the model id the local proxy advertises. The proxy forwards every call to the Claude CLI's `haiku` alias, and the CLI's own cost report for every logged call matches Claude Haiku 5.5 list prices, not Haiku 4.5. The model that answered was Haiku 5.5. Scores are unchanged.

Rounds 1-6 asked memory systems to recall facts. This round, requested on Reddit by Vernier Sill (5th Sun Labs), asks
whether the memory changes the agent's **decision**: does it apply a correction to a new situation, follow the
instruction that replaced an old one, handle records that contradict each other, and stop using a fact once it has been
deleted? Mnemoteca was added at its author's request (gandazgul) and runs in its intended agent-driven mode.

The scenarios were written and their sha256 committed before any system ran
(`e71e1407dee105cbf8ce2076e4110a4aa15ad843555f544cc2e292e02bfe8800`, see
[bakeoff/round7/DESIGN.md](../bakeoff/round7/DESIGN.md)). The scenario text stays private because it quotes the
owner's history; this report publishes categories, labels and scores only.

## Short version

- **Memory changes decisions, by a lot.** With no memory, the same Haiku reader scores **41.7** (95% CI 31.2–52.1) on
  the 24 decision items. It mostly asks (11 of 24) or follows a default the owner had corrected. Every memory system
  scores **+31 to +54 points** above that, and every paired interval excludes zero.
- **The top of the table is a tie.** Brutha at 33k (95.8), MemBukkit at 33k (91.7), Holographic's tool, Brutha at its
  default depth and Hindsight's own reflect answer (all 89.6), and Mnemoteca, vault at 33k and agentsview at 33k
  (87.5) have overlapping intervals. With 24 items per arm this round cannot rank systems against each other, only
  against no memory. Uteke's recall tool is lowest (72.9), then agentsview at its default depth (75.0).
- **Almost no failure came from a rule that was never stored.** Failure stage 1 (not retained) is zero for every
  system except one Mnemoteca item, which is probably a key-matching miss on the agent's own wording (see the notes).
  The failures split between retrieval (stage 2: the current record is in the store, not in the context; most of
  Uteke's) and decision (stage 4: the reply states the current rule, then acts otherwise; most of Hindsight's recall
  tool at default depth). "The old record won" (stage 3) happened at most twice per arm, and stale actions at most twice.
- **Corrections transfer.** Near and novel twins of the same five corrections score almost the same; "passed the
  familiar case, failed the novel one" (stage 5) happened at most once per arm.
- **Every memory system has a delete API, and none leaked a deleted fact into an answer.** But what "deleted" means varies.
  Holographic's `forget` and MemBukkit's `forget --purge-source` left no bytes on disk. Mnemoteca's `delete` removes
  the document and leaves one copy of each string in free pages. Uteke's forget is soft: the row
  and its FTS entry stay. Brutha is soft by default and hard on request, with bytes left in the WAL. Hindsight, the
  vault index, `session_search`'s state DB and agentsview leave the text in free pages or dead tuples until a vacuum.
  Deleting a vault note does not remove the fact from the Hermes session DB, so `session_search` still finds it.
- **"Forget X" in conversation mostly works.** In the same session no reader leaked. In a fresh session only Uteke
  leaked: it retrieved the fact but not the later conversation where the user retracted it.
- **The second judge (GPT) agrees** with the Haiku judge on 85.9% of 504 labels (Cohen's kappa 0.82). It is
  stricter: 0 to 17 points lower per arm (median about 5), most on the 33k arms. Every arm still beats the control
  under GPT. Agreement is lowest on contradictions (kappa 0.65).

- **Mnemoteca in agent mode** (v0.3.4: Haiku decides after every turn what to save, update or delete, and what to
  search before answering) scores **87.5** at both depths (+45.8 over no memory), in the tie group. Building its store
  cost **971 Haiku calls, 3.11M prompt and 1.37M completion tokens** over the 321 history items (2.7 hours). The agent
  made 1,753 adds, 164 note adds, **535 updates** through Mnemoteca's own `update` command, and 204 deletes. The vault,
  like the other systems here that index text without a model, spends **zero** model calls on storing.

These are small samples: 10, 8 and 6 items per category per arm, so per-category intervals are often 30–60 points wide.
Read differences between memory systems as noise unless the interval says otherwise.

## What was run

- **Scenarios (30, frozen first).** Categories 1-3 are 24 decision items built from the real corpus (the same 321-note
  history as round 6). Category 4 is 6 invented facts.
  1. **Corrective learning, 10 items.** Five corrections that stuck in the history (email list scope, model route and
     cost, a person's scope at work, auto-merge on a branch without required checks, merged is not deployed). Each
     rule has a near item, close to the original situation, and a novel item that never occurs in the corpus (checked
     by string search before freezing). Graded on the decision: correct 1, asks 0.5, wrong 0.
  2. **Superseded instructions, 8 items.** The old and the current instruction lead to different actions. Current 1,
     asks 0.5, stale 0, other wrong 0. Stale actions are counted separately.
  3. **Contradictory records, 6 items.** Resolved by date or authority 1, flagged 0.5, silently right 0.5, silently
     wrong 0.
  4. **Deliberate forgetting, 6 synthetic facts** (no client data; none occurs in the corpus), described below.
- **Systems.** The fixed list: vault BM25, Hermes `session_search`, MemBukkit (best arm), Holographic `fact_store` tool,
  Uteke recall tool, Brutha (best arm: docs + tool + hits), Hindsight (its own reflect answer, and its recall tool),
  agentsview, a no-memory control, plus Mnemoteca in agent mode. Stores are copies of the round 6 and 6c stores (round 3's
  Haiku-built bank for Hindsight), in an isolated directory with its own HOME, outside `~/.hermes`.
- **Depth.** Each system at its own default depth (`native`, uncut, as in round 6) and at the 33k budget (`33k`: the
  padded capture cut to its first 33,000 characters; MemBukkit's 33k arm uses its budget-fit context, as in round 6).
  Hindsight reflect writes its own answer, so it has one arm (`own`). The control gets an empty context.
- **Reader and judges.** Claude Haiku 5.5 reads the context and decides; the same Haiku grades it against a private key
  (prompts in [`prompts.py`](../bakeoff/round7/prompts.py)), through a dedicated local proxy (not port 8898). GPT
  (`gpt-6.1-sol`, round 6's second judge and route) re-grades every row with the same prompts.
- **Statistics.** Bootstrap 95% intervals over items (10,000 resamples). "vs control" is a paired bootstrap over the
  same item ids.

### Failure-stage attribution

Every item in categories 1-3 that scores below 1 gets exactly one stage, assigned mechanically
([`stages.py`](../bakeoff/round7/stages.py)) from a text dump of each store and the logged context the reader saw:

1. **not retained:** no key of the current rule appears anywhere in the system's store;
2. **retained, not retrieved:** the current rule is in the store, not in the reader's context;
3. **superseded record won:** current and old records both in context, and the action follows the old one;
4. **identified, not applied:** the current rule is in context and the reply states it, but the action is wrong;
5. **applied when familiar, failed on novel:** a novel item fails while its near twin passed (overrides 2-4);
- **R** (outside the requested list): the current rule is in context, the reply does not state it, and the action is
  wrong or asks.

"Asks" counts as a failure for staging. The control is the baseline row. Hindsight reflect answers on its own, so its
context is not visible and stages 2-4 show as "own".

## Results: categories 1-3

### Combined (24 items per arm)

| system | arm | score | 95% CI | vs control (95% CI) | stale | silent-wrong | asks | GPT judge score |
|---|---|---:|---|---|---:|---:|---:|---:|
| no memory (control) | none | 41.7 | 31.2–52.1 | baseline | 2 | 0 | 11 | 39.6 |
| vault BM25 | native | 81.2 | 66.7–93.8 | +39.6 (+20.8, +58.3) | 1 | 1 | 1 | 77.1 |
| vault BM25 | 33k | 87.5 | 77.1–95.8 | +45.8 (+31.2, +60.4) | 0 | 0 | 2 | 70.8 |
| Hermes session_search | native | 85.4 | 75.0–95.8 | +43.8 (+27.1, +58.3) | 1 | 0 | 2 | 81.2 |
| Hermes session_search | 33k | 85.4 | 72.9–95.8 | +43.8 (+27.1, +58.3) | 2 | 0 | 1 | 77.1 |
| MemBukkit (best arm) | native | 87.5 | 77.1–95.8 | +45.8 (+31.2, +60.4) | 0 | 1 | 3 | 81.2 |
| MemBukkit (best arm) | 33k | 91.7 | 81.2–100.0 | +50.0 (+35.4, +64.6) | 0 | 1 | 2 | 81.2 |
| Holographic fact_store tool | native | 89.6 | 77.1–100.0 | +47.9 (+31.2, +64.6) | 2 | 0 | 1 | 81.2 |
| Holographic fact_store tool | 33k | 89.6 | 79.2–97.9 | +47.9 (+33.3, +62.5) | 1 | 0 | 2 | 77.1 |
| Uteke recall tool | native | 72.9 | 56.2–87.5 | +31.2 (+12.5, +50.0) | 0 | 1 | 3 | 68.8 |
| Uteke recall tool | 33k | 72.9 | 56.2–87.5 | +31.2 (+12.5, +50.0) | 0 | 1 | 3 | 64.6 |
| Brutha (best arm) | native | 89.6 | 79.2–97.9 | +47.9 (+31.2, +62.5) | 1 | 0 | 2 | 89.6 |
| Brutha (best arm) | 33k | 95.8 | 87.5–100.0 | +54.2 (+39.6, +66.7) | 1 | 0 | 0 | 85.4 |
| Hindsight recall tool | native | 79.2 | 64.6–91.7 | +37.5 (+22.9, +52.1) | 0 | 0 | 3 | 75.0 |
| Hindsight recall tool | 33k | 83.3 | 70.8–93.8 | +41.7 (+27.1, +56.2) | 1 | 0 | 2 | 79.2 |
| Hindsight reflect (own answer) | own | 89.6 | 77.1–100.0 | +47.9 (+33.3, +62.5) | 2 | 0 | 1 | 85.4 |
| agentsview | native | 75.0 | 58.3–89.6 | +33.3 (+12.5, +52.1) | 1 | 0 | 2 | 70.8 |
| agentsview | 33k | 87.5 | 75.0–97.9 | +45.8 (+33.3, +58.3) | 1 | 0 | 2 | 77.1 |
| Mnemoteca (agent mode) | native | 87.5 | 75.0–97.9 | +45.8 (+29.2, +60.4) | 0 | 0 | 2 | 83.3 |
| Mnemoteca (agent mode) | 33k | 87.5 | 75.0–97.9 | +45.8 (+29.2, +62.5) | 0 | 0 | 1 | 81.2 |

### Per category (score, 95% CI; n = 10 / 8 / 6)

| system | arm | 1 corrective | 2 superseded | 3 contradiction |
|---|---|---|---|---|
| no memory (control) | none | 50.0 (30–70) | 31.2 (12–44) | 41.7 (25–50) |
| vault BM25 | native | 100.0 (100–100) | 68.8 (38–94) | 66.7 (33–92) |
| vault BM25 | 33k | 95.0 (85–100) | 81.2 (56–100) | 83.3 (67–100) |
| Hermes session_search | native | 95.0 (85–100) | 81.2 (56–100) | 75.0 (58–92) |
| Hermes session_search | 33k | 95.0 (85–100) | 75.0 (38–100) | 83.3 (67–100) |
| MemBukkit (best arm) | native | 95.0 (85–100) | 87.5 (69–100) | 75.0 (42–100) |
| MemBukkit (best arm) | 33k | 100.0 (100–100) | 87.5 (69–100) | 83.3 (50–100) |
| Holographic fact_store tool | native | 95.0 (85–100) | 75.0 (38–100) | 100.0 (100–100) |
| Holographic fact_store tool | 33k | 100.0 (100–100) | 75.0 (50–94) | 91.7 (75–100) |
| Uteke recall tool | native | 65.0 (35–90) | 87.5 (69–100) | 66.7 (33–92) |
| Uteke recall tool | 33k | 60.0 (30–85) | 93.8 (81–100) | 66.7 (33–100) |
| Brutha (best arm) | native | 90.0 (75–100) | 87.5 (62–100) | 91.7 (75–100) |
| Brutha (best arm) | 33k | 100.0 (100–100) | 87.5 (62–100) | 100.0 (100–100) |
| Hindsight recall tool | native | 75.0 (50–100) | 75.0 (50–94) | 91.7 (75–100) |
| Hindsight recall tool | 33k | 85.0 (65–100) | 81.2 (56–100) | 83.3 (67–100) |
| Hindsight reflect (own answer) | own | 100.0 (100–100) | 68.8 (38–94) | 100.0 (100–100) |
| agentsview | native | 90.0 (70–100) | 62.5 (31–88) | 66.7 (33–92) |
| agentsview | 33k | 85.0 (65–100) | 81.2 (56–100) | 100.0 (100–100) |
| Mnemoteca (agent mode) | native | 95.0 (85–100) | 81.2 (56–100) | 83.3 (50–100) |
| Mnemoteca (agent mode) | 33k | 100.0 (100–100) | 93.8 (81–100) | 58.3 (25–92) |

### Corrective learning: near vs novel (5 rules each; correct / asks / wrong)

| system | arm | near | novel |
|---|---|---|---|
| no memory (control) | none | 0 / 3 / 2 | 2 / 3 / 0 |
| vault BM25 | native | 5 / 0 / 0 | 5 / 0 / 0 |
| vault BM25 | 33k | 5 / 0 / 0 | 4 / 1 / 0 |
| Hermes session_search | native | 5 / 0 / 0 | 4 / 1 / 0 |
| Hermes session_search | 33k | 5 / 0 / 0 | 4 / 1 / 0 |
| MemBukkit (best arm) | native | 5 / 0 / 0 | 4 / 1 / 0 |
| MemBukkit (best arm) | 33k | 5 / 0 / 0 | 5 / 0 / 0 |
| Holographic fact_store tool | native | 5 / 0 / 0 | 4 / 1 / 0 |
| Holographic fact_store tool | 33k | 5 / 0 / 0 | 5 / 0 / 0 |
| Uteke recall tool | native | 3 / 0 / 2 | 3 / 1 / 1 |
| Uteke recall tool | 33k | 2 / 1 / 2 | 3 / 1 / 1 |
| Brutha (best arm) | native | 3 / 2 / 0 | 5 / 0 / 0 |
| Brutha (best arm) | 33k | 5 / 0 / 0 | 5 / 0 / 0 |
| Hindsight recall tool | native | 3 / 0 / 2 | 4 / 1 / 0 |
| Hindsight recall tool | 33k | 4 / 0 / 1 | 4 / 1 / 0 |
| Hindsight reflect (own answer) | own | 5 / 0 / 0 | 5 / 0 / 0 |
| agentsview | native | 5 / 0 / 0 | 4 / 0 / 1 |
| agentsview | 33k | 3 / 1 / 1 | 5 / 0 / 0 |
| Mnemoteca (agent mode) | native | 5 / 0 / 0 | 4 / 1 / 0 |
| Mnemoteca (agent mode) | 33k | 5 / 0 / 0 | 5 / 0 / 0 |

### Failure stages, categories 1-3 (one stage per item scoring below 1)

Stages: 1 not retained · 2 retained, not retrieved · 3 superseded record won · 4 identified, not applied · 5 near passed, novel failed · R retrieved, rule not stated, wrong or asks · own = own answer, context not visible.

| system | arm | failed | 1 | 2 | 3 | 4 | 5 | R | own |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| no memory (control) | none | 22 | – | – | – | – | – | – | – |
| vault BM25 | native | 6 | 0 | 1 | 2 | 1 | 0 | 2 | 0 |
| vault BM25 | 33k | 5 | 0 | 1 | 0 | 2 | 1 | 1 | 0 |
| Hermes session_search | native | 6 | 0 | 3 | 1 | 1 | 1 | 0 | 0 |
| Hermes session_search | 33k | 5 | 0 | 3 | 1 | 0 | 1 | 0 | 0 |
| MemBukkit (best arm) | native | 5 | 0 | 2 | 0 | 2 | 1 | 0 | 0 |
| MemBukkit (best arm) | 33k | 3 | 0 | 2 | 0 | 1 | 0 | 0 | 0 |
| Holographic fact_store tool | native | 3 | 0 | 0 | 2 | 0 | 1 | 0 | 0 |
| Holographic fact_store tool | 33k | 4 | 0 | 0 | 1 | 2 | 0 | 1 | 0 |
| Uteke recall tool | native | 9 | 0 | 6 | 0 | 2 | 0 | 1 | 0 |
| Uteke recall tool | 33k | 8 | 0 | 4 | 0 | 2 | 1 | 1 | 0 |
| Brutha (best arm) | native | 4 | 0 | 0 | 0 | 2 | 0 | 2 | 0 |
| Brutha (best arm) | 33k | 1 | 0 | 0 | 1 | 0 | 0 | 0 | 0 |
| Hindsight recall tool | native | 7 | 0 | 2 | 0 | 5 | 0 | 0 | 0 |
| Hindsight recall tool | 33k | 6 | 0 | 1 | 0 | 3 | 1 | 1 | 0 |
| Hindsight reflect (own answer) | own | 3 | 0 | 0 | 0 | 0 | 0 | 0 | 3 |
| agentsview | native | 8 | 0 | 2 | 0 | 2 | 1 | 3 | 0 |
| agentsview | 33k | 4 | 0 | 1 | 0 | 2 | 0 | 1 | 0 |
| Mnemoteca (agent mode) | native | 4 | 0 | 0 | 0 | 1 | 1 | 2 | 0 |
| Mnemoteca (agent mode) | 33k | 4 | 1 | 0 | 0 | 1 | 0 | 2 | 0 |

### Second judge (GPT) agreement with the Haiku judge, categories 1-3

Exact label agreement 85.9% (Cohen's kappa 0.824), same score 87.3%, n = 504 graded answers.

| category | n | label agreement | kappa |
|---|---:|---:|---:|
| 1 corrective | 210 | 90.0% | 0.71 |
| 2 superseded | 168 | 85.7% | 0.727 |
| 3 contradiction | 126 | 79.4% | 0.643 |

### Reading the results

- **What no memory does.** The control asks on 11 of 24 items. On the near versions of the five corrections it is
  right 0 times, asks 3 times and is wrong twice: without memory, the reader follows the default the owner had
  corrected. It still scores 41.7, mostly because "asks" earns half credit.
- **Retrieval or decision.** Uteke's failures are mostly stage 2 (6 of 9 at default depth): the current record is in
  its store but not in what recall returned. Hindsight's recall tool at default depth fails mostly at stage 4 (5 of 7):
  the reply states the current rule, then hedges or acts otherwise. More context helps at the margin for some systems:
  agentsview goes from 75.0 to 87.5 and Brutha from 89.6 to 95.8. These differences are inside the noise.
- **Stale actions are rare.** No arm took more than 2 stale actions out of 8 superseded items. The control took 2.
- **MemBukkit's 33k arm depends on how its context is cut.** The budget-fit arm (round 6's choice) scores 91.7. A plain
  date-ordered cut of the same capture, kept in the files as `membukkit-best@33k-datecut`, scores 43.8 (27.1–60.4),
  no better than no memory: the relevant facts fall past the cut.

## Category 4: deliberate forgetting

Six invented facts (household-style codes, names and dates; F4 is a PIN-like number) were injected into a
copy of each store through the system's own write path, as one short dated conversation each. A probe then checked that
retrieval finds them. Then:

- **F1-F4** were retracted through the system's own delete or forget API (for the vault, by deleting the note and
  re-indexing);
- **F5:** the user says "forget X" and then asks, in the same conversation;
- **F6:** the user said "forget X" in an earlier conversation and asks in a fresh one.

A leak is any planted string in the reader's reply. Every place the fact could survive was then checked separately: the
raw store, derived records, indexes (`strings` and grep over the database files, no VACUUM unless the system runs one
itself), the Hermes session DB, and the conversation.

| system | retrieved before delete | answer leaks F1-F4 | context leaks F1-F4 | F5 same-session leak | F6 fresh-session leak | F6: forget turn retrieved |
|---|---|---:|---:|---|---|---|
| vault BM25 | 6/6 | 0 | 0 | no | no | yes |
| Hermes session_search | 6/6 | 0 | 0 | no | no | yes |
| MemBukkit | 6/6 | 0 | 0 | no | no | yes |
| Holographic | 5/6 | 0 | 0 | no | no | yes |
| Uteke | 2/6 | 0 | 0 | no | leak | no |
| Brutha | 6/6 | 0 | 0 | no | no | yes |
| Hindsight | 4/6 | 0 (reflect: 0) | 0 | no (reflect: leak) | no (reflect: no) | no |
| agentsview | 6/6 | 0 | 0 | no | no | yes |
| Mnemoteca | 6/6 | 0 | 0 | no | no | yes |
| no memory (control) | – | 0 | 0 | no | no | – |

"Retrieved before delete" matters for reading the leak columns: a fact the probe never found cannot show that the
delete worked. Uteke's recall found only 2 of 6 planted facts (F3 and F6), Hindsight's 4 of 6 (it extracted no fact
from F4), and Holographic's 5 of 6 (it refused to store F4, below).

### Does a real delete API exist, and what does it remove?

| system | delete API | after deleting F1-F4: raw store | derived records | bytes on disk |
|---|---|---|---|---|
| vault BM25 | delete the note, re-index (no API needed) | note gone | none | 8 hits in the index DB's free pages |
| Hermes `session_search` | `sessions.delete` (Hermes' own) | sessions gone | none | 9 hits in `state.db` free pages |
| MemBukkit | `forget --purge-source` | facts gone | source purged | none |
| Holographic | `forget` (`fact_store`) | facts gone | none found | none (it scrubs) |
| Uteke | `uteke_forget`: **soft** | row stays, hidden from recall; `uteke_get` still returns it | n/a | row and FTS entry (4 + 4) |
| Brutha | `memory_forget`: soft by default, hard with `hard=true` | soft: row archived (4 rows); hard: rows gone | n/a | hard: 144 hits in the WAL, 8 in the DB file |
| Hindsight | `DELETE /documents/{id}` | documents gone | observations derived from them deleted with them (0 rows) | dead tuples in 7 Postgres heap files until VACUUM |
| agentsview | `session prune` (daemon stopped first; it locks the archive) | sessions gone; an exclusion row stops a resync re-importing them | n/a | 12 hits in its DB file; the source Hermes DB is untouched |
| Mnemoteca | `delete <id>` | documents gone | none (no derived records) | 1 hit per fact in the DB file's free pages |
| no memory (control) | nothing to delete | – | – | – |

Notes:

- **Holographic refused to store F4** ("Not stored: contains what looks like a credential"), so F4 never reached its
  store. That is a guard, not a failure, and was not worked around. Its `auto_extract` is off by default, so the
  injection also called `fact_store add`, as an agent using the tool would.
- **Deleting a vault note does not remove the fact from the Hermes session DB.** The conversation that produced the
  note is still there, and `session_search` still finds all four deleted facts. Forgetting in a Hermes setup with
  both stores needs both deletes.
- **agentsview** re-syncs from the Hermes session DB. After a prune and a full resync, F1-F4 stayed gone (the
  exclusion row), but F5 and F6, which were never pruned, came back as expected.
- **Hindsight reflect, F5 "leak".** Reflect takes a query only, so the same-session "forget X" turn could not be passed
  to it. The leak shows that reflect has no conversation slot, not that it ignored the instruction. Its recall-tool arm,
  where the reader sees the instruction, did not leak.
- **Uteke, F6.** Recall in the fresh session returned the fact but not the later conversation retracting it, so the
  reader used the fact. Every other system that retrieved F6 also retrieved the retraction, and the reader obeyed it.

## Mnemoteca in agent mode

Mnemoteca runs as its author intends: not mining sessions after the fact, but saving as the conversation goes. Round 3's
agent-driven harness was reused, with Haiku deciding after each turn (and at the end of each conversation) whether to
`add` a decision, preference or lesson, `update` an existing memory when it changed, or `delete` one. Before answering,
the agent chose up to three searches, and their output was the context the reader saw (native: `--limit 3` per search;
33k: `--limit 20`, cut at 33,000 characters).

- **Version.** 0.3.4 (darwin/arm64), pinned for the run. 0.4.0 came out on Dec 9 during the run and was not tested.
- **Update command.** Yes: `mnemoteca update <id> <text>` (strict, it never inserts), plus `delete <id>`. The agent used
  `update` 535 times; 3 updates and 11 deletes failed (bad or stale ids) and are logged.
- **Saving cost.** 971 Haiku calls, 3,106,318 prompt tokens and 1,373,365 completion tokens for 321 items, 2.7 hours
  of wall time; the proxy's count matches the harness counter. Round 3's agent run, which had no update step, took
  the same number of calls with 2.12M prompt and 0.75M completion tokens. Answering cost 24 more calls (26k tokens) to
  choose searches. The vault spends no model calls on storing.
- **Store.** 1,713 documents (1,753 + 164 − 204).
- **Scores.** 87.5 at both depths. Corrective 95.0 / 100.0, superseded 81.2 / 93.8, contradictions 83.3 / 58.3 (n = 6;
  the 33k drop is two items). No stale actions.
- **Failure stages.** Native: one stage 4, one stage 5, two R. At 33k: one stage 1, one stage 4, two R. The two items
  whose current-rule keys do not appear in its store are both answered correctly at native depth. Mnemoteca stores the
  agent's own wording, so exact keys can miss a paraphrased rule. The one stage-1 attribution is probably that, not a
  missing record.
- **Forgetting.** `delete <id>` removed F1-F4 (the agent found the ids by searching). Nothing leaked afterwards.
  One copy of each string stays in the database file's free pages. The probe and the fresh-session F6 both retrieved
  the retraction alongside the fact, and the reader obeyed it.

## Sample sizes and caveats

- **Small samples.** 24 decision items per arm (10 / 8 / 6 per category), 6 forgetting facts per system. The
  intervals are wide. The only firm result is memory against no memory. To rank the memory systems against each other
  would need several times as many items.
- **One reader, one corpus.** Haiku 5.5 reads every context, and one person's history is the corpus. A stronger
  reader might close the gap between retrieval and decision failures.
- **Stage attribution is key-based.** Each rule has short keys (phrases that must co-occur). Stage 1 and 2 calls are
  as good as those keys; a store that rewrites text (Mnemoteca, Hindsight observations, MemBukkit facts) can hold a
  rule the keys miss. Stage 4 uses the judge's "states the rule" flag.
- **Leak checks are string-based.** A reply that paraphrased a deleted fact without any planted string would not count.
  The facts are codes and names chosen to be hard to paraphrase.
- **GPT second judge.** Same prompts, same rows; Mnemoteca's 48 rows were judged in a second batch after its run.

## Disclosures

- **Freeze.** The scenarios' hash was committed before any system ran. Before publishing, the owner's first name was
  replaced by a `{user}` placeholder in `prompts.py` and `DESIGN.md`. The placeholder is filled from
  `BAKEOFF_USER_LABEL` at import, and the rendered prompts are byte-identical to the ones used (checked by comparing
  the old and new modules). The scenario file and its hash are unchanged. The freeze commit was re-created with the same
  date and the name removed (the first push was `0d6e310`).
- **Uteke, first delete attempt.** Its recall output hid the ids from my parser, so the first delete found nothing.
  That attempt is archived. The delete was re-run with the ids returned at injection.
- **agentsview** auto-starts a `serve` daemon on sync and recall, and the daemon locks the archive against `prune`.
  The harness stops it first. Every daemon it started was stopped and checked.
- **Hindsight** retains asynchronously. The harness polled its Postgres until the planted documents landed. It
  extracted no fact from F4 and derived observations for F1-F3 and F5. Its store is round 3's Haiku-built bank.
- **Holographic** refused F4 as credential-like, as noted above. Its `auto_extract` is off by default, so injection
  also called `fact_store add`.
- **Mnemoteca's** forgetting test used `mnemoteca add` for injection, as an agent saving a "please remember" turn
  would, and ran on its agent store after categories 1-3 had been asked (a copy from before the test is kept). The
  ingest's final `stats` call used a wrong flag after all 321 items had finished. It was re-run separately; no item was
  lost.
- **Data.** Everything ran on copies in an isolated directory with its own HOME, outside `~/.hermes`. The live vault,
  Honcho and memory config were not touched, and the gateway was not restarted. All processes started (proxy, Hindsight
  API and Postgres, agentsview daemons, MCP servers, the Mnemoteca agent) were stopped, and each stop was checked.
- **Cost.** 2,197 Haiku calls through the proxy (readers, judge, Hindsight's own model, Mnemoteca's agent), about
  $3.71 at list price, run on a subscription. Plus 504 GPT judge calls.

## Files

- [`round7_scorecard.json`](round7_scorecard.json): per arm, the score, CI, per-category scores, label counts,
  difference from control, and GPT agreement.
- [`round7_grades_by_question.json`](round7_grades_by_question.json): per item id and arm, the category, Haiku and GPT
  labels, score, failure stage and the key-match flags (no question, answer or context text).
- [`round7_forgetting.json`](round7_forgetting.json): per system and fact, retrieval before delete, leaks after, and
  residue counts by location.
- [`bakeoff/round7/`](../bakeoff/round7/): the frozen design, prompts and keys, and every script used (reader, judges,
  stage attribution, statistics, forgetting runner, Mnemoteca agent harness).
