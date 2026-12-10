# Round 9: two memory pairs, Honcho + vault against Brutha's Character primer + `memory_search`

The README said the repo owner's live setup, Honcho as the Hermes memory provider plus this vault, had "not been
tested as a unit yet". A reader on Reddit (J_Falken) described a different pair built from one product: Brutha's
saved default **Character**, loaded at the start of a chat by its **primer** tool (profile, standing rules and recent
context), **playbooks** loaded on demand, and `memory_search` for exact lookups such as PR and commit numbers.

Each pair covers two jobs: a profile that is always present, and exact lookups. This round runs both pairs on the
same corpus and the same new-chat setup as rounds 6 to 8, with each half of each pair and no memory as controls in
the same run.

Reader and judge: **Claude Haiku 5.5** on the Claude subscription, through the local Agent SDK proxy (its model id
`claude-haiku-4-5` is a label only). Second judge: GPT (`gpt-6.1-sol`) on the ChatGPT plan. Cost: $0.

## Short version

- **Neither pair beat the vault alone.** On round 6's 55 answerable questions the Honcho + vault pair scored **63.6**
  and the Brutha pair **60.0**, against the vault alone at **62.7** (GPT judge: 64.5, 57.3 and 64.5). On round 7's
  24 decision questions: **85.4**, **87.5** and **87.5**. Every pair-against-vault difference is inside the error
  bars under both judges.
- **The two pairs tie.** Honcho + vault minus Brutha pair: +3.6 on round 6 (CI -6.4 to +14.5), -2.1 on round 7
  (CI -20.8 to +16.7) and +16.7 on the profile probes (CI 0.0 to +33.3). The GPT judge puts all three at +7.3, 0.0
  and 0.0. No difference survives both judges.
- **The lookup half does almost all the work.** Without the lookup, both profiles answer little. Honcho alone scored
  10.0 on round 6 and Brutha's primer alone 6.4, against 0.0 for no memory. Adding the lookup lifted each by about
  50 points.
- **On round 7 decisions, Brutha's primer added something to its search.** The Brutha pair scored 87.5 against
  `memory_search` alone at 70.8 (+16.7, CI +4.2 to +33.3). The GPT judge agrees on direction but not significance
  (+10.4, CI -8.3 to +29.2). The vault alone already scored 87.5, so the primer brought Brutha's search up to the
  vault's level rather than past it.
- **On the profile probes, Brutha's Character beat Honcho's injected profile.** Profile half alone: Brutha primer
  36.7 against Honcho 13.3 (+23.3, CI +6.7 to +43.3; GPT +13.3, CI 0.0 to +33.3). Once the lookup is added, the
  vault or `memory_search` answers most probes anyway (vault alone 83.3, `memory_search` alone 80.0).
- **At the live config, Honcho's peer card never reaches the model.** The plugin puts the user representation
  (about 16,000 characters here) ahead of the card, then cuts the whole block to `contextTokens` x 4 = 8,000
  characters. With the live `contextTokens: 2000`, the 6-fact card was cut in all 103 chats. A sensitivity run at
  `contextTokens: 8000` delivered the card every time and scored no better (round 6 60.9, round 7 83.3, probes 70.0
  as a pair).
- **Cost per chat.** Honcho + vault added about 43,000 characters to the first turn in 0.14 s. The Brutha pair
  added about 35,000 characters. The primer itself took 3 ms, but choosing playbooks took about 2.3 s (one Haiku
  call). The vault alone added about 35,000 characters in 1 to 2 ms.
- **Nothing needed a paid tier or an account.** Character, playbooks and primer all worked on Brutha Solo v1.0.3 in
  its free mode (SoloFree, no license key).
- **Isolation held.** Brutha ran under a network-deny sandbox with DNS logging. It made no outbound attempts and no
  DNS lookups, and sent nothing to the model-download endpoint. A sandboxed `curl` positive control was blocked and
  logged, so the logger was working.

## The arms

Every question is a new chat. Each arm's context was captured once per question, then read and judged with the
round 6 and round 7 prompts, unchanged.

| Arm | What the reader sees |
|---|---|
| **Honcho + vault** (pair 1) | The Honcho plugin's system block plus its first-turn injection at the live config, then a `vault_search` result (BM25, top 8) |
| **Brutha pair** (pair 2) | Brutha's `primer` output (default Character plus playbook list), then the playbooks the agent chose to load, then a `memory_search` result (limit 10, hits only) |
| vault | The `vault_search` result alone |
| Honcho | The Honcho injection alone |
| Brutha `memory_search` | Round 8b's per-turn store, `memory_search` limit 10, hits only (the 8b arm) |
| Brutha primer (diagnostic) | The profile half of pair 2 alone: primer plus chosen playbooks |
| no memory | Nothing |
| Honcho (ctx 8k) + vault, Honcho (ctx 8k) | Sensitivity: the same with Honcho's `contextTokens` raised to 8000, so its peer card survives the cut |

In a pair, the profile comes first and the lookup result after it, as a chat would see them. The total is cut at
60,000 characters (the reader cap used in rounds 6 to 8). Only the ctx 8k pair ever reached the cap, and the cut
dropped the tail of its vault result. A pair's latency is the sum of its two parts.

### How each pair was built

**Honcho.** A separate Honcho 3.8.0 stack ran on its own Colima VM with its own Postgres, Redis, Ollama, ports and
workspace. It used the same image digest and settings as the live stack, and the live instance was never touched.
The corpus was fed through Hermes' own MemoryManager and the Honcho plugin 1.2.0, chat by chat and turn by turn, as
in round 3: 321 items, 814 turns, 164 memory-tool notes. Honcho's deriver queue was drained (1,655 of 1,655) before
any question was asked. The plugin used the live config (`recallMode: context`, dialectic off, `contextTokens: 2000`,
`prefetchSearchTokens: 600`, injection every turn).

After ingest the peer card was empty. Honcho builds peer cards in its "dreams", so one `omni` dream per observer and
one `card_refresh` dream were scheduled through Honcho's own API. They finished before any question, leaving a 6-fact
card for the assistant-observes-user pair, which is the card the plugin reads. This step is the only one that went
beyond the plugin's defaults. The live instance gets the same dreams on its own schedule.

**Brutha.** This is the closed v1.0.3 binary from round 8b, sha256
`ccea4bc4b1941d3a56e93bdecfce8dbc39a315a8c923165f1bf0747049d2b1c3`, re-checked and identical. It ran on a copy of
round 8b's per-turn store (one `memory_save` per note and per chat or Kanban turn). The `memory_search` control used
an untouched copy, and the pair used a copy that also holds the Character.

The Character was built the way Brutha's own Steward Character tells an agent to set one up:

1. `character_activate("brutha")` (read only) to load the Steward's setup rules: three questions (who the user is,
   what standing rules they want, what is current), a persona of at most 3,500 characters, and playbooks for
   procedures that only apply some of the time.
2. `memory_synthesize`, once per Steward question, over the store (30 memories each).
3. **The one step not done by a Brutha tool:** the persona and playbook text were written by the agent model (Claude
   Haiku 5.5) from those three dossiers. The Steward expects the user to answer its questions in chat, and no user
   was present, so the model answered from the corpus. The prompt is in
   [`bakeoff/round9/build_character.py`](../bakeoff/round9/build_character.py).
4. `character_save(is_default_primer=true)` saved a 3,182-character persona.
5. `character_playbook_save` (an admin tool, called through `brutha_tool_call`) saved 9 playbooks of 700 to 1,400
   characters each (rule, workflow, checklist and reference kinds). The first attempt used kinds outside Brutha's
   allowed set and was rejected by its database. That store was archived and the build re-run on a fresh copy.

In each chat, the agent calls `primer` first. The primer returns the default Character plus a list of playbook
titles. The agent then decides which playbooks fit the question (one Haiku call with a fixed prompt, written before
any scoring) and loads them with `character_playbook_get`. On average it loaded 0.5 to 1.0 playbooks per chat, and
none of its choices failed to load.

**One gap needed a bridge.** The v1.0.3 primer lists playbook titles but not the `playbook_slug` that
`character_playbook_get` needs, and a wrong slug returns an error that does not list the valid ones. The only tool
that returns slugs, `character_playbook_list`, returns the full text of every playbook (about 12,700 characters
here), which would defeat on-demand loading. The harness therefore calls it once per run, outside the timed and
counted chat, and maps the titles the agent chose to slugs. A first capture without this mapping loaded no playbooks
at all. It was archived, not scored.

## Scores

### Round 6 harness: 42 original + 20 frozen new questions

Score = (correct + 0.5 partial) / answerable x 100. GPT judge in brackets. 95% CI from 10,000 bootstrap resamples of
questions (seed 6). 55 answerable (37 original + 18 new). All arms declined all 7 trick questions.

| Arm | All 55 | 95% CI | 37 original | 18 new | Context added (chars, mean) | Latency (median) |
|---|---:|---|---:|---:|---:|---:|
| **Honcho + vault** | **63.6** (64.5) | 53.6 to 73.6 | 74.3 (78.4) | 41.7 (36.1) | 43,057 | 0.14 s |
| vault | **62.7** (64.5) | 52.7 to 72.7 | 78.4 (85.1) | 30.6 (22.2) | 34,850 | 0.001 s |
| Honcho (ctx 8k) + vault | 60.9 (63.6) | 50.9 to 70.9 | 71.6 (79.7) | 38.9 (30.6) | 67,058 | 0.13 s |
| **Brutha pair** | **60.0** (57.3) | 49.1 to 70.9 | 70.3 (68.9) | 38.9 (33.3) | 35,088 | 2.31 s |
| Brutha `memory_search` | 54.5 (62.7) | 43.6 to 65.5 | 67.6 (75.7) | 27.8 (36.1) | 28,016 | 0.017 s |
| Honcho (ctx 8k) | 15.5 (15.5) | 8.2 to 23.6 | 14.9 (14.9) | 16.7 (16.7) | 32,179 | 0.13 s |
| Honcho | 10.0 (6.4) | 4.5 to 16.4 | 10.8 (6.8) | 8.3 (5.6) | 8,178 | 0.14 s |
| Brutha primer | 6.4 (8.2) | 1.8 to 11.8 | 6.8 (8.1) | 5.6 (8.3) | 7,112 | 2.29 s |
| no memory | 0.0 (0.0) | | 0.0 | 0.0 | 0 | |

Round 8b's same-harness numbers for comparison: vault 79.7 and Brutha per-turn hits 79.7, both at 33k on the 37
original questions. The vault's 78.4 here is within a point and a half of that.

### Round 7 harness: 24 decision questions

Scenario file sha256 `e71e1407dee105cbf8ce2076e4110a4aa15ad843555f544cc2e292e02bfe8800`, checked before the run.
Categories: 10 corrective, 8 superseded, 6 contradiction. Score = mean label credit x 100 (round 7's credit table).

| Arm | Score | 95% CI | Context added (mean) | Latency (median) |
|---|---:|---|---:|---:|
| **Brutha pair** | **87.5** (81.2) | 75.0 to 97.9 | 34,288 | 2.34 s |
| vault | **87.5** (79.2) | 75.0 to 97.9 | 39,700 | 0.002 s |
| **Honcho + vault** | **85.4** (81.2) | 72.9 to 95.8 | 47,906 | 0.14 s |
| Honcho (ctx 8k) + vault | 83.3 (81.2) | 68.8 to 93.8 | 71,907 | 0.14 s |
| Brutha `memory_search` | 70.8 (70.8) | 52.1 to 87.5 | 26,745 | 0.018 s |
| Brutha primer | 54.2 (50.0) | 39.6 to 68.8 | 7,540 | 2.33 s |
| Honcho (ctx 8k) | 52.1 (47.9) | 35.4 to 68.8 | 32,178 | 0.14 s |
| Honcho | 47.9 (37.5) | 33.3 to 62.5 | 8,177 | 0.13 s |
| no memory | 41.7 (35.4) | 33.3 to 50.0 | 0 | |

### Profile probes: 17 new questions, scored separately

These questions ask about the user's standing preferences and rules, which a profile should answer without a
search: time zone, accounts, repository visibility, approval rules, credential handling, model choice and similar.
They were written from the corpus only, checked against it, then frozen and hashed before any arm ran (sha256
`79fd5af0ed2a16a522d6f1de3e5135aa0e4c1a536165528dc730c409ab79efe7`). Two of them ask about things the corpus never
says and should be declined. All 17 passed the privacy grep and are published in
[`round9_profile_probes.json`](round9_profile_probes.json), with the user's name replaced by "the user".

**One probe is flagged.** R09's answer key is a 2026-11-03 admin-merge rule that the corpus later replaces: a
2026-11-22 brief requires an explicit per-merge waiver, and the reviewer gates were retired on 2026-12-01. Several
arms gave the newer rule and were graded wrong against the stale key. The frozen file was not edited. Scores are
given with and without R09.

| Arm | 15 answerable | 95% CI | Without R09 (14) | Context added (mean) | Latency (median) |
|---|---:|---|---:|---:|---:|
| **Honcho + vault** | **83.3** (73.3) | 66.7 to 96.7 | 89.3 (78.6) | 42,657 | 0.14 s |
| vault | **83.3** (76.7) | 66.7 to 96.7 | 85.7 (82.1) | 34,449 | 0.002 s |
| Brutha `memory_search` | 80.0 (76.7) | 60.0 to 96.7 | 85.7 (82.1) | 32,599 | 0.019 s |
| Honcho (ctx 8k) + vault | 70.0 (70.0) | 50.0 to 90.0 | 75.0 (75.0) | 66,658 | 0.13 s |
| **Brutha pair** | **66.7** (73.3) | 50.0 to 83.3 | 71.4 (78.6) | 39,346 | 2.18 s |
| Brutha primer | 36.7 (33.3) | 16.7 to 60.0 | 39.3 (35.7) | 6,836 | 2.16 s |
| Honcho (ctx 8k) | 20.0 (16.7) | 3.3 to 40.0 | 21.4 (17.9) | 32,180 | 0.13 s |
| Honcho | 13.3 (20.0) | 0.0 to 30.0 | 14.3 (21.4) | 8,180 | 0.14 s |
| no memory | 0.0 (0.0) | | 0.0 | 0 | |

All arms declined both unanswerable probes.

## Paired comparisons

Paired bootstrap on the same question ids, 10,000 resamples, seed 6. Haiku judge first, GPT judge second.

| Comparison | Round 6 (55) | Round 7 (24) | Probes (15) |
|---|---|---|---|
| Honcho + vault minus Brutha pair | +3.6 (-6.4 to +14.5); GPT +7.3 (-5.5 to +20.0) | -2.1 (-20.8 to +16.7); GPT 0.0 | +16.7 (0.0 to +33.3); GPT 0.0 (-20.0 to +20.0) |
| Honcho + vault minus vault | +0.9 (-7.3 to +9.1); GPT 0.0 | -2.1 (-14.6 to +10.4); GPT +2.1 | 0.0 (-16.7 to +16.7); GPT -3.3 |
| Brutha pair minus vault | -2.7 (-14.5 to +8.2); GPT -7.3 (-19.1 to +4.5) | 0.0 (-16.7 to +16.7); GPT +2.1 | -16.7 (-36.7 to +6.7); GPT -3.3 |
| Brutha pair minus Brutha `memory_search` | +5.5 (-0.9 to +11.8); GPT **-5.5 (-11.8 to -0.9)** | **+16.7 (+4.2 to +33.3)**; GPT +10.4 (-8.3 to +29.2) | **-13.3 (-26.7 to -3.3)**; GPT -3.3 (-20.0 to +10.0) |
| Brutha primer minus Honcho (profile halves) | -3.6 (-10.0 to +2.7); GPT +1.8 | +6.2 (-6.2 to +18.8); GPT +12.5 (0.0 to +25.0) | **+23.3 (+6.7 to +43.3)**; GPT +13.3 (0.0 to +33.3) |
| Honcho (ctx 8k) + vault minus Honcho + vault | -2.7 (-11.8 to +5.5); GPT -0.9 | -2.1 (-16.7 to +12.5); GPT 0.0 | -13.3 (-26.7 to 0.0); GPT -3.3 (-10.0 to 0.0) |

Bold marks an interval that excludes zero. The other judge confirms none of the bold results. The closest is
Brutha primer against Honcho on the probes: both judges favour Brutha's Character, and GPT's interval runs from
0.0 to +33.3.

The Brutha pair against `memory_search` alone flips sign between judges on round 6, and the probe gap is mostly
grading noise. On R12 and R13 the two arms gave the same core content and got "partial" against "correct". Read it as no
reliable effect from adding the primer, except on round 7, where both judges lean towards the primer helping.

Judge agreement (Haiku against GPT, all labels): round 6 80.3% (kappa 0.75), round 7 84.7% (kappa 0.82), probes
83.7% (kappa 0.78). Round 6's figure was 77% (kappa 0.71).

## Why the profiles helped so little here

- **The tests mostly ask for things a search finds.** The round 6 questions ask for exact details. Profile probes
  were added to give a profile its best case, and even there a plain search answered 80 to 83% of them, because
  the same standing rules are written in the notes the search returns.
- **Honcho's profile was cut before the model saw it.** At the live config the injected block is about 8,000
  characters of the user representation (a long list of dated observations), with no card and no search
  results in any of the 103 chats. This matches how the live setup is configured today. Raising `contextTokens` delivered the card and the
  search section, and still did not raise any score.
- **Brutha's Character is short and general.** At 3,182 characters, it holds the user's main rules and current
  defaults, which is why its primer alone scored 36.7 on the probes against Honcho's 13.3. Detail beyond that sits
  in playbooks, which the agent loads only when it judges them relevant (on 6 of 17 probes).
- **More context was not better.** The ctx 8k Honcho pair carried 67,000 to 72,000 characters and scored no higher,
  and on the probes slightly lower, than the live-config pair.

## What primer, Characters and playbooks needed

Nothing beyond the free mode. `license_status` reported `SoloFree` with no license key. `primer`, `character_save`,
`character_activate`, `character_playbook_get` and `memory_synthesize` are always-available tools. `character_playbook_save` and
`character_playbook_list` are admin tools, reached through `brutha_tool_call`, and both worked without a key. No
account, no purchase and no Pro tier were used.

## Isolation and network

- Brutha ran only under `sandbox-exec` with a network-deny profile, with `log stream` recording sandbox denials and
  DNS requests from its process, and the Hugging Face endpoint pointed at a local logger.
- During the whole round, the denial log recorded **no outbound attempt and no DNS request** from Brutha, and the
  local Hugging Face logger received **no requests**.
- Positive control: `curl https://example.com` under the same profile failed (exit 6), and the log recorded
  `deny(1) network-outbound /private/var/run/mDNSResponder`. The logger was working.
- Honcho ran in its own VM. Every model call went to the round's own proxy and every embedding to the round's own
  Ollama.
- The live Hermes config, live Honcho instance, its config and the gateway were not touched. All runs used sandbox
  `HERMES_HOME` and `HOME` folders.

## Caveats

- **One user, one month, small samples.** The 95% intervals are 20 to 40 points wide on 24 or 15 questions. The
  pairs tie at this sample size; that is not proof that they are equal.
- **The Character was written by a model, not by the user.** Brutha expects the user to answer its Steward's three
  questions. Here Claude Haiku 5.5 answered from Brutha's own `memory_synthesize` dossiers. A Character written by
  the real user could be sharper.
- **The playbook choice is one Haiku call per chat.** In a real chat the agent would make that choice within its own
  turn, so the 2.3 s latency is an upper bound. The slug bridge (see above) is a harness step a real agent would not
  have, and without it no playbook would load.
- **The Honcho dreams were started by hand.** On a live instance they run on Honcho's own schedule. The card they
  produced was cut away at the live config anyway.
- **Round 6 rows are first-turn only.** A profile may matter more later in a long chat, after the search result has
  scrolled away. This round does not test that.
- **R09's answer key is stale** (see above). It is flagged rather than removed so the frozen set stays as frozen.

## Files

- [`round9_scorecard.json`](round9_scorecard.json): every arm's scores, CIs, both judges, paired comparisons,
  context and latency, per harness.
- [`round9_grades_by_question.json`](round9_grades_by_question.json): one row per harness, arm and question id with
  both labels, context size and latency. No question, answer or context text.
- [`round9_profile_probes.json`](round9_profile_probes.json): the 17 frozen probes, their answer keys, hash and the
  R09 flag.
- [`round9_setup.json`](round9_setup.json): how each pair was built (sizes, counts, tools, timings, tiers,
  isolation evidence).
- Code: [`bakeoff/round9/`](../bakeoff/round9/) (`build_character.py`, `primer_cap.py`, `read.py`, `stats.py`,
  `publish.py`).
