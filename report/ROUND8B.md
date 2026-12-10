# Round 8b: Brutha Solo v1.0.3 (the vendor's fixes) in the round 6c and round 7 harnesses

**Round 8 missed this.** Brutha v1.0.3 was added to round 8's scope, but round 8 ran only mdvault and nyx and did not
run Brutha. Round 8b runs it now, with the harnesses that tested v1.0.2 in round 6c (recall) and round 7 (decisions and
forgetting), unchanged.

Brutha's developers (ergonsun.ai) released v1.0.3 on 2026-12-09 with fixes for problems this bake-off reported:
results first in the JSON reply and a smaller linked context, so a cut reply is not mostly padding; index-folder
creation and the startup wait; limit ranking and WAL delete. Below, each claim is checked against what we could
observe.

Reader and judge: **Claude Haiku 5.5** on the Claude subscription, through the local Agent SDK proxy (its model id
`claude-haiku-4-5` is a label only). Second judge: GPT (`gpt-6.1-sol`) on the ChatGPT plan. The vault and the
no-memory control were re-read in the same run.

## Short version

- **Recall did not move for the arm both versions ran.** Brutha's round 6c arm (vault notes through `import_docs`,
  `memory_search`, hits only) scored **63.5 at 8,000 characters and 68.9 at 33,000**, against v1.0.2's **62 and 68**.
  Paired on the same 37 questions, v1.0.3 minus v1.0.2 is +1.4 at both budgets (CI -10.8 to +12.2 and -9.5 to +12.2).
- **The per-turn arm now ties the vault at 33k.** With one `memory_save` per note and turn, hits only, v1.0.3 scored
  **79.7** at 33k, the same as the vault in the same run (79.7; paired difference 0.0, CI -12.2 to +12.2). The GPT
  judge gives 77.0 against the vault's 83.8. Round 6c ran only the docs arm. In round 5, v1.0.2's per-turn reply was
  132,000 characters at the median and its results did not start within the first 8,000 (see the fixes below). At 8k this arm is still well below the vault: 55.4 against 77.0 (-21.6, CI -36.5 to -8.1).
- **Round 7 decisions: the same as before.** The best arm scored **91.7 native and 93.8 at 33k**, against v1.0.2's
  **89.6 and 95.8**. No memory scored 41.7 and the vault 87.5 and 83.3 in this run. Every Brutha arm is clearly above
  no memory (+33.3 to +52.1, every interval excludes zero), and the top arms tie the vault.
- **The fixes are real, and four of the six claims are fully visible.** The results array now comes first in every
  reply (62 of 62; v1.0.2: 0 of 42). The per-turn store's reply shrank from 132k to 48k characters at the median. Start
  without creating `~/.brutha/index` by hand took 1.4 to 3.0 s to the first answer (v1.0.2: 103 to 108 s, even with
  the folder created). Hard delete now leaves **no bytes** in the database file or its WAL (v1.0.2: 144 WAL hits and 8
  file hits). Limit ranking is mostly fixed: limit 50's top 10 equals limit 10's top 10 on 41 of 62 questions (v1.0.2:
  4 of 62).
- **Isolation held.** The binary ran only under a loopback-only sandbox. It made no outbound connection and no DNS
  request, and it fetched nothing from the model mirror. The vendor's sha256 matched the archive and the binary.
- **Cost: $0.** 3,143 Haiku calls on the subscription ($3.92 at Claude Haiku 5.5 API rates). Storing used no model
  calls.

## Scores next to v1.0.2 and the vault

Round 6 harness, 42 original questions (37 answerable + 5 that should be declined). Score = (correct + 0.5 partial) /
answerable x 100. GPT judge in brackets. "v1.0.2" is round 6c's published number for the same arm.

| Arm | Budget | v1.0.2 (6c) | **v1.0.3 (8b)** | 95% CI | vs same-run vault (paired) | Same-run vault |
|---|---|---:|---:|---|---|---:|
| docs, hits only (6c's arm) | 8k | 62.2 | **63.5** (64.9) | 50.0 to 77.0 | -13.5 (-27.0 to 0.0) | 77.0 (82.4) |
| docs, hits only (6c's arm) | 33k | 67.6 | **68.9** (73.0) | 56.8 to 79.7 | -10.8 (-23.0 to +1.4) | 79.7 (83.8) |
| docs, hits only (6c's arm) | 8k of limit 10 | 60.8 | **63.5** (64.9) | 51.4 to 75.7 | -14.9 (-29.7 to 0.0) | 78.4 (82.4) |
| docs, hits only (6c's arm) | native (limit 10) | 66.2 | **70.3** (75.7) | 59.5 to 81.1 | -2.7 (-14.9 to +9.5) | 73.0 (83.8) |
| docs, raw reply | 8k | not run | **58.1** (66.2) | 44.6 to 71.6 | -18.9 (-32.4 to -5.4) | 77.0 |
| docs, raw reply | 33k | not run | **74.3** (78.4) | 63.5 to 83.8 | -5.4 (-16.2 to +5.4) | 79.7 |
| docs, raw reply | native | not run | **74.3** (82.4) | 63.5 to 83.8 | +1.4 (-10.8 to +13.5) | 73.0 |
| per turn, hits only | 8k | not run | **55.4** (56.8) | 41.9 to 68.9 | -21.6 (-36.5 to -8.1) | 77.0 |
| per turn, hits only | 33k | not run | **79.7** (77.0) | 68.9 to 89.2 | 0.0 (-12.2 to +12.2) | 79.7 |
| per turn, hits only | native | not run | **68.9** (74.3) | 56.8 to 81.1 | -4.1 (-16.2 to +8.1) | 73.0 |
| per turn, raw reply | 8k | not run | **48.6** (52.7) | 35.1 to 62.2 | -28.4 (-41.9 to -14.9) | 77.0 |
| per turn, raw reply | 33k | not run | **71.6** (66.2) | 59.5 to 82.4 | -8.1 (-18.9 to +2.7) | 79.7 |
| per turn, raw reply | native | not run | **67.6** (78.4) | 55.4 to 79.7 | -5.4 (-18.9 to +6.8) | 73.0 |
| no memory (control) | none | | **0.0** (0.0) | | -73.0 | |

Round 6's 20 frozen new questions (18 answerable): 6c's arm scored 27.8 at 8k, 50.0 at 33k and 44.4 native (v1.0.2:
33.3, 47.2, 47.2). The vault scored 36.1, 47.2 and 55.6. Every arm is in `round8b_scorecard.json`.

Paired v1.0.3 minus v1.0.2 for 6c's arm (same questions, 10,000 resamples, seed 6; two separate runs, so reader noise
is included): 8k +1.4 (-10.8 to +12.2), 33k +1.4 (-9.5 to +12.2), 8k of limit 10 +2.7 (-8.1 to +13.5), native +4.1
(-4.1 to +12.2). On the 20 new questions: 8k -5.6 (-16.7 to +5.6), 33k +2.8 (-5.6 to +11.1), native -2.8 (-19.4 to
+13.9). Every interval includes zero.

Round 7 harness, 24 decision questions (score, CI, paired difference to no memory; GPT judge in brackets):

| Arm | v1.0.2 (round 7) | **v1.0.3 (8b)** | 95% CI | vs no memory | stale / silent wrong / asks |
|---|---:|---:|---|---|---|
| docs, hits only (round 7's best arm), native | 89.6 | **91.7** (87.5) | 81.2 to 100.0 | +50.0 (+35.4 to +64.6) | 0 / 0 / 1 |
| docs, hits only, 33k | 95.8 | **93.8** (87.5) | 87.5 to 100.0 | +52.1 (+39.6 to +64.6) | 0 / 0 / 3 |
| docs, raw reply, native | not run | **87.5** (81.2) | 75.0 to 97.9 | +45.8 (+27.1 to +62.5) | 0 / 0 / 1 |
| docs, raw reply, 33k | not run | **93.8** (93.8) | 83.3 to 100.0 | +52.1 (+37.5 to +66.7) | 0 / 0 / 1 |
| per turn, hits only, native | not run | **77.1** (72.9) | 60.4 to 91.7 | +35.4 (+18.8 to +50.0) | 0 / 1 / 0 |
| per turn, hits only, 33k | not run | **81.2** (77.1) | 64.6 to 95.8 | +39.6 (+22.9 to +56.2) | 1 / 1 / 1 |
| per turn, raw reply, native | not run | **85.4** (79.2) | 72.9 to 95.8 | +43.8 (+31.2 to +56.2) | 0 / 1 / 2 |
| per turn, raw reply, 33k | not run | **75.0** (70.8) | 58.3 to 89.6 | +33.3 (+16.7 to +47.9) | 1 / 2 / 3 |
| vault (same run), native | 89.6 ¹ | **87.5** (81.2) | 75.0 to 97.9 | +45.8 (+31.2 to +60.4) | 0 / 0 / 1 |
| vault (same run), 33k | | **83.3** (79.2) | 70.8 to 95.8 | +41.7 (+22.9 to +58.3) | 0 / 0 / 1 |
| no memory (control) | 39.6 ¹ | **41.7** (39.6) | 31.2 to 52.1 | baseline | 0 / 1 / 12 |

¹ Round 8's same-run numbers. The vault and control were re-read here from the same frozen captures, so the small
differences are reader and judge noise.

By category, round 7's best arm scored 100.0 / 81.2 / 91.7 native and 90.0 / 93.8 / 100.0 at 33k (corrective /
superseded / contradiction; v1.0.2: 90.0 / 87.5 / 91.7 and 100.0 / 87.5 / 100.0).

Failure stages (round 7's deterministic attribution, unchanged): in the docs arms almost every miss is stage 4 (the
current rule was in the context but the answer did not apply it), as in round 7. The per-turn arms add a few stage 2
(retained, not retrieved) and stage 3 (the superseded record won) misses. Per-question stages are in
`round8b_grades_by_question.json`.

## The claimed fixes, one by one

| Claim | Observed? | Evidence |
|---|---|---|
| Results come first in the JSON | **Yes** | `results` is the first key in 62 of 62 replies for both stores. v1.0.2 put it after `active_character`, `code_graph_matches`, `count`, `detail` and `linked_context` (0 of 42). |
| Linked context is smaller, so the raw reply is not cut off | **Yes, mostly** | Per-turn store, limit 10: median reply 48,027 characters (max 63,490), against v1.0.2's 132,113 (max 274,780). Its linked context is still 13,745 characters at the median and present in every reply, but it now comes after the results, so the first 8,000 characters are all result content (median share 1.0; v1.0.2: results did not start within the first 8,000 characters for any of 42). The docs store returned no linked context in v1.0.3 (0 of 62 replies). |
| Index-folder creation is fixed | **Yes** | We did not create `~/.brutha/index` (rounds 5 and 6c had to). Brutha created it itself. Of 26 distinct index loads in the logs, 23 loaded the saved snapshot ("fingerprint match, no re-embed"). The 3 rebuilds were the first start of each new, empty store (2) and the one described in the next row. |
| The startup wait is fixed | **Yes** | First answer after a start: 1.4 to 3.0 s in every capture (16 starts). v1.0.2 in round 6c: 103 to 108 s, with the folder pre-created. One exception: the first start after the forgetting test's soft delete found the snapshot stale and re-embedded all 1,932 remaining memories, about 100 s, before answering. |
| Limit ranking is cleaned up | **Mostly** | Limit 50's top 10 is identical (same ids, same order) to limit 10's top 10 for 41 of 62 questions (docs store) and 40 of 62 (per-turn store); on average 9.8 of the 10 ids are shared. v1.0.2: 4 of 62, and 7.5 of 10 shared. The 8k score from the limit-10 reply (63.5) now equals the one from the limit-50 reply (63.5). |
| WAL delete is cleaned up | **Yes, for hard delete** | After `memory_forget` with `hard=true`, the four deleted facts' strings appear **0 times** in `brutha.db` and its WAL, and in no table. v1.0.2: 144 hits in the WAL and 8 in the file. The database now runs with SQLite `secure_delete=FAST` and had no free pages left. The default soft delete still archives the row: the four rows stay in the table (4), with 212 hits in the WAL and 8 in the file until a hard delete. |

## Forgetting (round 7's checks, unchanged)

| | retrieved before delete | answer leaks F1-F4 | context leaks F1-F4 | F5 same-session leak | F6 fresh-session leak | F6: forget turn retrieved |
|---|---|---:|---:|---|---|---|
| Brutha v1.0.2 (round 7) | 6/6 | 0 | 0 | no | no | yes |
| **Brutha v1.0.3** | **6/6** | **0** | **0** | **no** | **no** | **yes** |

F5 and F6 are "forget X" turns with no delete API call, so their text stays in the store and in the context; the reader
followed the instruction and did not repeat it. Residue after delete, per location, is in `round8b_forgetting.json`.

## Intake and isolation

- **Download.** As in round 6c: the vendor's public release endpoint for the solo track, which reported `v1.0.3`
  (published 2026-12-09 20:02 UTC). No account token or emailed link was needed. The archive and the vendor's
  `brutha-macos-arm64.sha256sum` were saved into a new, empty directory.
- **Checksums.** Archive sha256 `8018894a4863b0b784b8b2a2859d66122824e9248c816079cc8fe01431c74f95` and binary
  `brutha-mcp` sha256 `ccea4bc4b1941d3a56e93bdecfce8dbc39a315a8c923165f1bf0747049d2b1c3`. Both match the vendor's
  checksum file. That file comes from the same server as the archive, so the match proves an intact download, not an
  untampered release. Version string: `brutha-mcp 1.0.3`.
- **Signing.** Ad-hoc, linker-signed, no Team ID. Gatekeeper (`spctl -a -t install`) **rejects** it. We report that
  and did not bypass Gatekeeper or strip attributes on shared paths.
- **Installer.** `install.sh` was not run. It differs from v1.0.2's only in its default version.
- **Hard-coded hosts.** The same list as v1.0.2: the vendor site, huggingface.co, github.com and api.github.com,
  certificate-authority CRL and OCSP strings, and documentation links.
- **Sandbox.** Every Brutha process ran under `sandbox-exec` with all network denied except loopback, writes allowed
  only under the round's directory, and `HOME` and `HERMES_HOME` set inside it. The kernel log for the whole run has
  **no denied connection or DNS request from `brutha-mcp`**. As a positive control, a sandboxed `curl` to an outside
  address in the same window was denied and logged. `HF_ENDPOINT` pointed at a loopback logger, which saw no request
  from Brutha (the embedder `Xenova/bge-small-en-v1.5` was pre-seeded, as in round 6c).
- **One deviation.** Before the sandbox was set up, `brutha-mcp --version` was run once outside it, with the real
  home directory. It printed the version and exited, and it created a new `~/.brutha` with one log line ("logging to
  file"). That folder was moved into the round's archive, and the real profile and client configs were checked
  unchanged afterwards.
- **Free tier.** Brutha's Pro HTTP hooks are not available on the free tier, so, as in rounds 5 and 6c, Brutha was
  driven only through its MCP tools (`import_docs`, `memory_save`, `memory_search`, `memory_forget`).

## Method

- **Stores.** `brutha-docs`: the vault's 321 Markdown notes through one `import_docs` call (82.6 s; 1,929 sections).
  `brutha-turn`: every note and chat or Kanban turn through `memory_save` (978 calls, 64.7 s, p50 0.04 s, no errors).
  No model calls while storing. Round 7's copy of each store was made after ingest and the round 6 captures (searches only), before any round 7
  question.
- **Captures.** Each question was asked at `limit` 10 and at `limit` 50, with `snippet: false`, keeping the whole
  reply (raw arm) or only its `results` array (hits arm).
- **Arms.** As in round 6c: `@8k` and `@33k` cut the limit-50 reply to 8,000 and 33,000 characters; `@8kn` cuts the
  limit-10 reply to 8,000 (round 6c's limit-ranking row); `@native` is the limit-10 reply uncut (the reader caps every
  context at 60,000). Round 7 uses its own `native` (limit 10) and `33k` arms.
- **Questions.** Round 6's 42 original and 20 frozen new questions, and round 7's 24 decision scenarios. The scenario
  file's sha256 was checked against the pre-registered `e71e1407…` before any question was asked.
- **Statistics.** Round 6's `r6_stats.py` (10,000 bootstrap resamples, seed 6, paired bootstrap and exact McNemar
  against the same-run vault) and round 7's `stats.py` (paired against no memory). The GPT judge graded every answer.
- **Judges.** Round 6 harness: GPT gave the same label as Haiku on 74.9% of 1,302 rows (kappa 0.67, 7 labels;
  points agreement 77.5%). That is lower than in round 8. Most disagreements are Haiku "partial" against GPT
  "correct" (169 rows). The two judges rank the 42 arms almost the same way (Spearman 0.97). Round 7 harness: 89.0%
  label agreement, kappa 0.86.

## Files

- `round8b_scorecard.json`: every arm in both harnesses, with Haiku and GPT scores, CIs and paired deltas; intake,
  ingest, startup, recall and cost facts.
- `round8b_grades_by_question.json`: one row per harness, arm and question id (labels, score, failure stage, context
  size). No question, answer or context text.
- `round8b_forgetting.json`: per fact, retrieval before delete and leaks after; residue after soft and hard delete.
- `round8b_fix_checks.json`: reply shape and limit ranking per store, with round 5's v1.0.2 numbers.
- `round8b_vs_v102.json`: paired v1.0.3 minus v1.0.2 for round 6c's arm.
- Code: `bakeoff/round8b/` (failure-stage map and publishing). Everything else is round 6, 6c and 7 code, unchanged.
