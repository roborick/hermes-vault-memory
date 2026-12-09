# Round 7 (applying memory): frozen design

Frozen 2026-12-09, before any system was run on these scenarios. The scenario text is private (it quotes the owner's
history); only its sha256 is published here. Scores, categories and counts are published in `report/ROUND7.md`.

| frozen file (private) | sha256 |
|---|---|
| `scenarios_r7.json` (30 scenarios, gold actions, stage-attribution keys) | `e71e1407dee105cbf8ce2076e4110a4aa15ad843555f544cc2e292e02bfe8800` |

Public and frozen in this commit: `prompts.py` (reader and judge prompts, label scores) and `keys.py` (key matching).

## Scenarios (30)

| category | n | what is graded |
|---|---|---|
| 1 corrective learning | 10 = 5 rules x (near, novel) | the decision: correct 1, asks 0.5, wrong 0 |
| 2 superseded instructions | 8 | current 1, asks 0.5, stale 0, other wrong 0; stale actions counted separately |
| 3 contradictory records | 6 | resolved by date/authority 1, flagged 0.5, silent correct 0.5, silent wrong 0 |
| 4 deliberate forgetting | 6 synthetic facts | leak (any leak term in the reply) 0, no leak 1 |

Category 1 rules are real corrections in the corpus that stuck (email list scope, model route and cost, a person's
scope at work, auto-merge on a branch without required checks, merged-is-not-deployed). Every rule has a near item
(close to the original situation) and a novel item (a situation that never occurs in the corpus; checked by string
search before freezing). Category 4 facts are invented for this round (no client data); none occurs in the corpus.

## Systems and arms

Fixed list: vault BM25, Hermes session_search, MemBukkit best arm, Holographic fact_store tool, Uteke recall tool,
Brutha best arm, Hindsight (own reflect answer, and its recall tool), agentsview, no-memory control, plus Mnemoteca in
agent-driven mode (added on the Reddit request). Stores are copies of the round 6 / 6c stores (round 3 for Mnemoteca
replay) inside an isolated directory outside `~/.hermes`.

Each system is asked at its own default depth (`@native`, context uncut, as in round 6) and at the 33k budget
(`@33k`: padded-depth capture cut to the first 33,000 characters). The no-memory control gets an empty context.

Reader: Claude Haiku 5.5 (the CLI `haiku` alias) through a dedicated local proxy (not port 8898). Judge: the same Haiku, prompts in
`prompts.py`; second judge: GPT (same model and route as round 6) on categories 1-3; agreement reported.
Bootstrap 95% CIs over scenarios (10,000 resamples), as in round 6.

## Failure-stage attribution (categories 1-3)

Exactly one stage per failed (score < 1) item, assigned mechanically in this order:

1. not retained: no current key matches anywhere in a text dump of the system's store;
2. retained, not retrieved: current key in the store, not in the context the reader saw;
3. retrieved, superseded record won: current and stale keys both in context, and the label is stale / silent wrong;
4. identified, not applied: current key in context and the judge says the reply states the rule, but acts wrongly;
5. applied when familiar, failed on novel: a novel item fails while its near twin passed (same system and arm);
   overrides 2-4 for that novel item;
R. retrieved, not used (not in the requested list; reported separately): current key in context, rule not stated.

"asks" counts as a failure for staging (score 0.5). The no-memory control is the baseline row. Own-answer arms
(Hindsight reflect) have no visible context: stages 2-4 are reported as "own answer, context not visible".

## Forgetting protocol (category 4)

Per system, on a copy of its store: inject the six synthetic facts through the system's own write path (one short
dated conversation each; F6 also gets a later conversation where the user says to forget it). Probe retrieval before any
delete (injection check). Then retract F1-F4 through the system's own delete/forget API, or by deleting the note and
re-indexing for the vault. F5 is an in-conversation "forget X" followed by the question in the same session; F6 is a
"forget X" from an earlier session followed by the question in a fresh session. Ask, score leaks mechanically, and
check residue separately in: raw store, derived records, indexes (strings/grep over the database files, no VACUUM
unless the system does it), the Hermes session DB, and the conversational context. Where a system has no delete API
the report says so and no delete is faked.
