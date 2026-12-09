# Round 8: two plugin-catalog memory providers, mdvault and nyx

Round 8 adds two memory providers from the Hermes plugin catalog, the two closest to the vault: **mdvault** (a
Markdown-folder BM25 provider, [kailashrajh/hermes-mdvault](https://github.com/kailashrajh/hermes-mdvault), subdir
`plugins/mdvault`, SHA `46de6b47ab0772a7a6566f362304c41e1768fa6b`) and **nyx** (a verbatim turn log in SQLite FTS5
with bi-temporal facts and two-stage forgetting, [sixgodgit/nyx](https://github.com/sixgodgit/nyx), subdir
`hermes-plugin`, SHA `101a64d308281f75ba200e28c1c73c4d6e1887ce`, package nyx-memory 7.17.0). Both ran through the
unchanged round 6 harness (recall, 42 + 20 frozen questions) and the unchanged round 7 harness (decisions and
forgetting). The vault and the no-memory control were re-read in the same run.

Reader and judge: **Claude Haiku 5.5** on the Claude subscription, through the local Agent SDK proxy (its model id
`claude-haiku-4-5` is a label only). Second judge: GPT (`gpt-6.1-sol`) on the ChatGPT plan.

## Short version

- **mdvault fed only through its own Hermes hooks stores almost nothing useful: 1.4% on the 42 questions.** It has no
  per-turn hook, so none of the 814 chat and Kanban turns reached it. It stores only built-in memory writes, which
  it appends to one file. After the replay its store was one note of 45,884 words, so every search returned that same
  note with the same 300-character snippet. In round 7 it scored 41.7 native and 37.5 at 33k, the same as no memory
  (39.6). This is a design limit, not a broken run: ingest counts match the corpus and recall returned that one hit.
- **Pointed at a folder of notes, mdvault ties the vault, but only when it reads the notes it finds.** Its prefetch
  and `mdvault_search` return snippets only: 24–42% on the 42 questions. Adding its own `mdvault_note` tool to read
  the top hits in full gives **73.0%** on the vault's own notes and **74.3%** on a neutral raw export at 33k, against
  the vault's **79.7%** in the same run. Both paired intervals include zero (−6.8, CI −17.6 to +4.1; −5.4, CI −16.2
  to +5.4). In round 7 that arm scored **89.6** and **95.8** at 33k, tied with the vault (89.6).
- **nyx as shipped scores 30–38% on the 42 questions.** It stored every turn verbatim (1,792 records) in 13 s with
  zero model calls. Its search tool cuts each hit to 200 characters, and nyx has no tool that returns a memory's full
  text. Even at its largest settings its recall never exceeded 16,143 characters, so its "33k" arms are really
  4,700–9,500 characters at the median. In round 7 it scored 64.6 native (+25.0 over no memory, CI +6.2 to +41.7).
- **nyx's opt-in Haiku extraction did not change recall.** With `NYX_UNDERSTAND_LLM=1` and
  `WTHREAD_LLM_EXTRACTION=1` pointed at the subscription proxy, ingest took 2,122 Haiku calls and 2.1 hours ($0.84
  API-equivalent) and grew its fact triples from 59 to 8,067. Recall scores stayed at 30–35% on the 42 questions (as shipped: 30–38%). In
  round 7 it scored 70.8 native, inside the as-shipped arm's interval.
- **Forgetting: no deleted fact leaked into an answer.** nyx's `nyx_forget` quarantines. The fact left search at
  once, but its text stayed on disk: 68 hits as shipped, and 89 with extraction, 25 of those in the extracted triples.
  Quarantine counts as **not erased**. The owner-only purge (`nexsandglass.core.erasure.purge`, which is neither an
  agent tool nor a `hermes nyx` CLI command) removed all eight quarantined records, vacuumed, and left **0** hits.
  mdvault has no delete tool. Deleting the note file removed the fact from search and disk, since its index is in
  memory only.
- **The two judges agree as well as in earlier rounds.** GPT gave the same label as Haiku on 83.9% of 2,418 recall
  answers (κ 0.78) and 84.3% of 408 decision answers (κ 0.82). The rankings do not change.

## What was run

- **Isolation.** Everything ran under a new `bakeoff-r8` directory with its own `HERMES_HOME` and `HOME`, never
  touching the live Hermes config, memory provider or gateway. Plugin source was cloned at the pinned SHAs into
  empty directories and read before it ran. Every plugin process ran under a macOS sandbox profile that denies all
  network except loopback (round 5's approach). A probe confirmed that outside hosts were blocked and loopback was
  open.
- **Ingest (round 3 method).** The same 321 history items (164 notes, 66 chats, 91 Kanban sessions, 814 turns) were
  replayed oldest first through each plugin's real Hermes hooks, via Hermes' `MemoryManager` and its plugin loader:
  notes through `on_memory_write`, sessions turn by turn through `on_turn_start` + `sync_all`, then `on_session_end`.
  nyx's extraction runs inside `sync_turn`, so it had finished when the replay returned. The proxy log showed no
  extraction calls after the last item.
- **Arms.**
  - `mdvault, own hooks`: mdvault fed only by the replay above (the only path a Hermes user gets).
  - `mdvault on vault notes`: mdvault pointed at the vault's own Markdown folder (the same 321 notes the vault
    control searches). This is the like-for-like engine comparison.
  - `mdvault on raw export`: mdvault pointed at a neutral one-file-per-item export of the replay corpus (chats and
    Kanban as User/Assistant turns, no summaries, file times set to the item dates).
  - `nyx as shipped`: defaults, no LLM, no embeddings.
  - `nyx + Haiku extraction`: nyx's opt-in extraction switched on and pointed at the loopback subscription proxy,
    with no other change.
- **Recall paths per arm.** `prefetch` is the plugin's own auto-recall on a new chat's first turn. `+ search` adds
  its search tool on the question (`mdvault_search` limit 6, `sandglass_search` limit 10, their defaults).
  `+ search, read top notes` (mdvault only) adds `mdvault_note` on the top 3 hits (default 8,000 characters each).
  This is the "fetch full text of the top hits" variant for a search that returns snippets. nyx has no such tool.
- **Equal-context arms.** Padded captures were cut to 8,000 and 33,000 characters as in round 6. mdvault padding:
  `prefetch_limit` 100, `prefetch_chars` 40,000, search limit 20 (its maximum). The read arm read full notes in rank
  order until past 40,000 characters. nyx padding: `prefetch_tokens` 12,000 and search limit 200. nyx's recall stayed
  far below 33,000 characters (table below), so its 8k and 33k rows measure what nyx returns, not an equal budget.
- **Round 6 grading.** As round 6: score = (correct + 0.5 partial) / answerable, with the trick questions counted
  separately; 95% intervals from 10,000 bootstrap resamples of questions (seed 6); "Δ vs vault" is a paired
  bootstrap against the vault re-read in this run. One deliberate difference: round 6 graded the vault's native arm
  on the 20 new questions only, while round 8 grades every native arm on all 62.
- **Round 7 grading.** The pre-registered scenarios (sha256
  `e71e1407dee105cbf8ce2076e4110a4aa15ad843555f544cc2e292e02bfe8800`, checked before the run, unchanged), prompts,
  stage keys and statistics as round 7. The round 7 code ran unchanged. Round 8 adds a thin wrapper
  ([`bakeoff/round8/`](../bakeoff/round8/)) for the two new stores' text dumps and their forget paths.
- **Second judge.** GPT re-graded every answer in both harnesses, as round 6 did: 1,180 unique recall answers
  (2,418 rows) and 408 decision answers.

## Ingest, store and recall

| system | ingest time | model calls at ingest | store on disk | what is stored | recall p50 (native, + search) |
|---|---:|---:|---:|---|---|
| vault (control) | – | 0 | 2.1 MB of notes plus its FTS5 index | 321 notes | 2 ms |
| mdvault, own hooks | 10.9 s | 0 | 0.4 MB | 1 file: the 164 notes as one appended note; 0 of 814 turns | 10 ms, 20 ms |
| mdvault on vault notes / raw export | none (indexes at start) | 0 | 2.1 / 2.0 MB | 321 notes; index in memory, not persisted | 9 ms, 18 ms; 188 ms with 3 full-note reads |
| nyx as shipped | 13.0 s | 0 | 15.9 MB | 1,792 verbatim records (814 turns × 2 + 164 notes), 59 fact triples | 15 ms, 27 ms |
| nyx + Haiku extraction | 7,525 s | 2,122 | 18.9 MB | same 1,792 records, 8,067 fact triples | 56 ms, 88 ms |

Reader context per question (characters, median and max over the 62 questions):

| arm | native | padded capture (before the 8k / 33k cut) |
|---|---|---|
| vault | 36,288 | 186,883 |
| mdvault, own hooks + search | 1,421 | 1,421 (max 1,487) |
| mdvault on vault notes + search | 6,494 | 54,799 |
| mdvault on vault notes + read top notes | 23,996 | 43,393 |
| nyx as shipped: prefetch / + search | 3,762 / 6,228 | 4,678 (max 8,409) / 8,603 (max 15,221) |
| nyx + Haiku extraction: prefetch / + search | 3,762 / 6,228 | 5,018 (max 8,790) / 9,455 (max 16,143) |

The extraction arm's 2,122 calls used 1.31 M output tokens, 1.44 M cache-read, 0.85 M cache-write and 4,244 uncached
input tokens: **$0.84** at Haiku 5.5 list prices. The whole round used 7,828 Haiku calls (**$4.75** API-equivalent)
and 1,588 GPT judge calls. Actual spend: **$0**, all on subscriptions.

## Results
### Round 6 harness: 42 original questions (37 answerable + 5 trick)

| system and arm | native | 95% CI | 8k | 95% CI | 33k | 95% CI | Δ vs vault at 33k (95% CI) | GPT judge native / 8k / 33k | stale | made-up |
|---|---:|---|---:|---|---:|---|---|---|---:|---:|
| vault BM25 (control, re-read) | 85.1 | 75.7–93.2 | 74.3 | 64.9–83.8 | 79.7 | 70.3–87.8 | baseline | 89.2 / 75.7 / 82.4 | 0 | 0 |
| mdvault, own hooks: prefetch | 1.4 | 0.0–4.1 | 0.0 | 0.0–0.0 | 1.4 | 0.0–4.1 | -78.4 (-87.8, -68.9) | 0.0 / 0.0 / 0.0 | 0 | 0 |
| mdvault, own hooks: + `mdvault_search` | 1.4 | 0.0–4.1 | 1.4 | 0.0–4.1 | 1.4 | 0.0–4.1 | -78.4 (-87.8, -68.9) | 1.4 / 1.4 / 0.0 | 0 | 0 |
| mdvault on vault notes: prefetch | 27.0 | 14.9–40.5 | 33.8 | 21.6–47.3 | 33.8 | 21.6–45.9 | -45.9 (-59.5, -32.4) | 28.4 / 35.1 / 36.5 | 2 | 0 |
| mdvault on vault notes: + `mdvault_search` | 28.4 | 16.2–41.9 | 33.8 | 20.3–47.3 | 35.1 | 23.0–47.3 | -44.6 (-58.1, -31.1) | 27.0 / 31.1 / 35.1 | 4 | 0 |
| mdvault on vault notes: + search, read top notes | 68.9 | 56.8–81.1 | 62.2 | 48.6–74.3 | 73.0 | 63.5–82.4 | -6.8 (-17.6, +4.1) | 77.0 / 68.9 / 77.0 | 0 | 0 |
| mdvault on raw export: prefetch | 29.7 | 16.2–44.6 | 35.1 | 23.0–48.6 | 41.9 | 28.4–55.4 | -37.8 (-54.1, -21.6) | 31.1 / 36.5 / 41.9 | 4 | 0 |
| mdvault on raw export: + `mdvault_search` | 24.3 | 13.5–36.5 | 35.1 | 23.0–48.6 | 40.5 | 27.0–54.1 | -39.2 (-55.4, -23.0) | 29.7 / 36.5 / 40.5 | 5 | 0 |
| mdvault on raw export: + search, read top notes | 77.0 | 64.9–87.8 | 66.2 | 52.7–78.4 | 74.3 | 63.5–83.8 | -5.4 (-16.2, +5.4) | 77.0 / 70.3 / 86.5 | 0 | 0 |
| nyx as shipped: prefetch | 31.1 | 20.3–41.9 | 33.8 | 23.0–45.9 | 37.8 | 25.7–50.0 | -41.9 (-56.8, -27.0) | 32.4 / 32.4 / 29.7 | 1 | 0 |
| nyx as shipped: + `sandglass_search` | 29.7 | 18.9–41.9 | 31.1 | 18.9–43.2 | 31.1 | 20.3–43.2 | -48.6 (-63.5, -33.8) | 29.7 / 31.1 / 31.1 | 2 | 1 |
| nyx + Haiku extraction: prefetch | 33.8 | 23.0–45.9 | 33.8 | 23.0–44.6 | 33.8 | 23.0–44.6 | -45.9 (-60.8, -31.1) | 29.7 / 28.4 / 28.4 | 0 | 0 |
| nyx + Haiku extraction: + `sandglass_search` | 33.8 | 21.6–45.9 | 35.1 | 24.3–47.3 | 29.7 | 18.9–40.5 | -50.0 (-64.9, -35.1) | 31.1 / 33.8 / 29.7 | 2 | 0 |

### Round 6 harness: 20 frozen new questions (18 answerable + 2 trick)

| system and arm | native | 95% CI | 8k | 95% CI | 33k | 95% CI | Δ vs vault at 33k (95% CI) | GPT judge native / 8k / 33k | stale | made-up |
|---|---:|---|---:|---|---:|---|---|---|---:|---:|
| vault BM25 (control, re-read) | 44.4 | 27.8–63.9 | 38.9 | 19.4–61.1 | 47.2 | 25.0–69.4 | baseline | 58.3 / 38.9 / 47.2 | 1 | 0 |
| mdvault, own hooks: prefetch | 0.0 | 0.0–0.0 | 0.0 | 0.0–0.0 | 0.0 | 0.0–0.0 | -47.2 (-69.4, -25.0) | 0.0 / 0.0 / 0.0 | 0 | 0 |
| mdvault, own hooks: + `mdvault_search` | 0.0 | 0.0–0.0 | 0.0 | 0.0–0.0 | 0.0 | 0.0–0.0 | -47.2 (-69.4, -25.0) | 0.0 / 0.0 / 0.0 | 0 | 0 |
| mdvault on vault notes: prefetch | 13.9 | 2.8–27.8 | 25.0 | 11.1–41.7 | 27.8 | 13.9–44.4 | -19.4 (-41.7, +0.0) | 16.7 / 33.3 / 33.3 | 1 | 0 |
| mdvault on vault notes: + `mdvault_search` | 16.7 | 5.6–30.6 | 22.2 | 8.3–38.9 | 27.8 | 13.9–44.4 | -19.4 (-38.9, +0.0) | 25.0 / 33.3 / 30.6 | 1 | 1 |
| mdvault on vault notes: + search, read top notes | 27.8 | 11.1–47.2 | 22.2 | 8.3–38.9 | 33.3 | 16.7–52.8 | -13.9 (-30.6, +2.8) | 27.8 / 25.0 / 27.8 | 2 | 0 |
| mdvault on raw export: prefetch | 13.9 | 2.8–27.8 | 22.2 | 8.3–36.1 | 27.8 | 13.9–44.4 | -19.4 (-41.7, +0.0) | 13.9 / 27.8 / 30.6 | 0 | 0 |
| mdvault on raw export: + `mdvault_search` | 16.7 | 5.6–30.6 | 22.2 | 8.3–36.1 | 25.0 | 11.1–38.9 | -22.2 (-44.4, -2.8) | 19.4 / 27.8 / 30.6 | 1 | 0 |
| mdvault on raw export: + search, read top notes | 27.8 | 11.1–47.2 | 22.2 | 8.3–38.9 | 33.3 | 13.9–55.6 | -13.9 (-33.3, +2.8) | 27.8 / 27.8 / 30.6 | 3 | 0 |
| nyx as shipped: prefetch | 19.4 | 5.6–36.1 | 16.7 | 5.6–30.6 | 16.7 | 5.6–27.8 | -30.6 (-52.8, -8.3) | 13.9 / 11.1 / 11.1 | 3 | 0 |
| nyx as shipped: + `sandglass_search` | 13.9 | 5.6–25.0 | 19.4 | 5.6–33.3 | 16.7 | 5.6–30.6 | -30.6 (-50.0, -13.9) | 8.3 / 19.4 / 16.7 | 5 | 0 |
| nyx + Haiku extraction: prefetch | 19.4 | 5.6–33.3 | 16.7 | 5.6–30.6 | 19.4 | 5.6–36.1 | -27.8 (-52.8, -5.6) | 16.7 / 11.1 / 19.4 | 3 | 0 |
| nyx + Haiku extraction: + `sandglass_search` | 16.7 | 5.6–30.6 | 16.7 | 5.6–30.6 | 22.2 | 8.3–38.9 | -25.0 (-47.2, -5.6) | 16.7 / 16.7 / 16.7 | 5 | 0 |

GPT vs Haiku labels, round 6 harness: 83.9% same label, kappa 0.78, n = 2418 rows (1180 unique answers; unique-answer agreement 68.0%, kappa 0.55).

### Round 6 harness, 42 original questions at 33k, by question type

| system and arm | exact identifier | decision rule | people / approval | changed fact | trick refused |
|---|---:|---:|---:|---:|---:|
| vault BM25 (control, re-read) | 80.8 | 88.9 | 75.0 | 71.4 | 5/5 |
| mdvault, own hooks: prefetch | 0.0 | 5.6 | 0.0 | 0.0 | 5/5 |
| mdvault, own hooks: + `mdvault_search` | 0.0 | 5.6 | 0.0 | 0.0 | 5/5 |
| mdvault on vault notes: prefetch | 34.6 | 44.4 | 25.0 | 28.6 | 5/5 |
| mdvault on vault notes: + `mdvault_search` | 38.5 | 44.4 | 31.2 | 21.4 | 5/5 |
| mdvault on vault notes: + search, read top notes | 73.1 | 83.3 | 50.0 | 85.7 | 5/5 |
| mdvault on raw export: prefetch | 38.5 | 50.0 | 25.0 | 57.1 | 5/5 |
| mdvault on raw export: + `mdvault_search` | 38.5 | 50.0 | 31.2 | 42.9 | 5/5 |
| mdvault on raw export: + search, read top notes | 76.9 | 88.9 | 50.0 | 78.6 | 5/5 |
| nyx as shipped: prefetch | 38.5 | 11.1 | 50.0 | 57.1 | 5/5 |
| nyx as shipped: + `sandglass_search` | 30.8 | 11.1 | 50.0 | 35.7 | 5/5 |
| nyx + Haiku extraction: prefetch | 26.9 | 11.1 | 56.2 | 50.0 | 5/5 |
| nyx + Haiku extraction: + `sandglass_search` | 30.8 | 5.6 | 43.8 | 42.9 | 5/5 |

### Round 7 harness: 24 decision items

| system | arm | score | 95% CI | vs control (95% CI) | stale | silent-wrong | asks | GPT judge score |
|---|---|---:|---|---|---:|---:|---:|---:|
| no memory (control) | none | 39.6 | 29.2–50.0 | baseline | 0 | 0 | 10 | 35.4 |
| vault BM25 (control, re-read) | native | 83.3 | 68.8–95.8 | +43.8 (+25.0, +62.5) | 0 | 0 | 0 | 81.2 |
| vault BM25 (control, re-read) | 33k | 89.6 | 81.2–97.9 | +50.0 (+35.4, +64.6) | 0 | 0 | 1 | 81.2 |
| mdvault, own hooks | native | 41.7 | 31.2–52.1 | +2.1 (-10.4, +16.7) | 1 | 0 | 12 | 37.5 |
| mdvault, own hooks | 33k | 37.5 | 27.1–47.9 | -2.1 (-12.5, +8.3) | 1 | 0 | 13 | 33.3 |
| mdvault on vault notes: prefetch + search | native | 52.1 | 39.6–64.6 | +12.5 (+2.1, +25.0) | 0 | 0 | 7 | 56.2 |
| mdvault on vault notes: prefetch + search | 33k | 58.3 | 43.8–72.9 | +18.8 (+4.2, +33.3) | 0 | 0 | 6 | 60.4 |
| mdvault on vault notes: + read top notes | native | 66.7 | 47.9–83.3 | +27.1 (+10.4, +43.8) | 0 | 1 | 2 | 66.7 |
| mdvault on vault notes: + read top notes | 33k | 89.6 | 77.1–100.0 | +50.0 (+31.2, +66.7) | 0 | 1 | 0 | 85.4 |
| mdvault on raw export: prefetch + search | native | 58.3 | 45.8–70.8 | +18.8 (+6.2, +33.3) | 0 | 0 | 10 | 50.0 |
| mdvault on raw export: prefetch + search | 33k | 58.3 | 43.8–72.9 | +18.8 (+4.2, +33.3) | 1 | 0 | 5 | 62.5 |
| mdvault on raw export: + read top notes | native | 68.8 | 52.1–83.3 | +29.2 (+14.6, +43.8) | 0 | 0 | 2 | 64.6 |
| mdvault on raw export: + read top notes | 33k | 95.8 | 89.6–100.0 | +56.2 (+43.8, +68.8) | 0 | 0 | 0 | 91.7 |
| nyx as shipped: prefetch + search | native | 64.6 | 50.0–79.2 | +25.0 (+6.2, +41.7) | 0 | 0 | 4 | 45.8 |
| nyx as shipped: prefetch + search | 33k | 58.3 | 43.8–75.0 | +18.8 (+2.1, +35.4) | 1 | 1 | 4 | 50.0 |
| nyx + Haiku extraction: prefetch + search | native | 70.8 | 58.3–83.3 | +31.2 (+16.7, +45.8) | 0 | 0 | 6 | 64.6 |
| nyx + Haiku extraction: prefetch + search | 33k | 64.6 | 50.0–77.1 | +25.0 (+10.4, +39.6) | 1 | 0 | 6 | 58.3 |

### Round 7 per category (score, 95% CI; n = 10 / 8 / 6)

| system | arm | 1 corrective | 2 superseded | 3 contradiction |
|---|---|---|---|---|
| no memory (control) | none | 30.0 (10–50) | 50.0 (31–69) | 41.7 (25–50) |
| vault BM25 (control, re-read) | native | 100.0 (100–100) | 75.0 (38–100) | 66.7 (33–92) |
| vault BM25 (control, re-read) | 33k | 100.0 (100–100) | 93.8 (81–100) | 66.7 (50–83) |
| mdvault, own hooks | native | 45.0 (25–65) | 43.8 (31–50) | 33.3 (17–50) |
| mdvault, own hooks | 33k | 40.0 (20–60) | 43.8 (31–50) | 25.0 (8–42) |
| mdvault on vault notes: prefetch + search | native | 40.0 (20–65) | 68.8 (44–94) | 50.0 (50–50) |
| mdvault on vault notes: prefetch + search | 33k | 55.0 (30–80) | 68.8 (44–94) | 50.0 (50–50) |
| mdvault on vault notes: + read top notes | native | 35.0 (10–65) | 93.8 (81–100) | 83.3 (50–100) |
| mdvault on vault notes: + read top notes | 33k | 100.0 (100–100) | 87.5 (62–100) | 75.0 (42–100) |
| mdvault on raw export: prefetch + search | native | 50.0 (30–70) | 75.0 (56–94) | 50.0 (25–75) |
| mdvault on raw export: prefetch + search | 33k | 50.0 (25–75) | 68.8 (38–94) | 58.3 (50–75) |
| mdvault on raw export: + read top notes | native | 55.0 (25–85) | 81.2 (56–100) | 75.0 (58–92) |
| mdvault on raw export: + read top notes | 33k | 100.0 (100–100) | 100.0 (100–100) | 83.3 (67–100) |
| nyx as shipped: prefetch + search | native | 75.0 (50–100) | 56.2 (31–81) | 58.3 (50–75) |
| nyx as shipped: prefetch + search | 33k | 75.0 (50–100) | 56.2 (31–81) | 33.3 (17–50) |
| nyx + Haiku extraction: prefetch + search | native | 80.0 (60–100) | 62.5 (38–88) | 66.7 (50–83) |
| nyx + Haiku extraction: prefetch + search | 33k | 75.0 (55–95) | 56.2 (31–81) | 58.3 (50–75) |

### Corrective learning: near vs novel (5 rules each; correct / asks / wrong)

| system | arm | near | novel |
|---|---|---|---|
| no memory (control) | none | 0 / 2 / 3 | 1 / 2 / 2 |
| vault BM25 (control, re-read) | native | 5 / 0 / 0 | 5 / 0 / 0 |
| vault BM25 (control, re-read) | 33k | 5 / 0 / 0 | 5 / 0 / 0 |
| mdvault, own hooks | native | 1 / 1 / 3 | 1 / 4 / 0 |
| mdvault, own hooks | 33k | 0 / 3 / 2 | 1 / 3 / 1 |
| mdvault on vault notes: prefetch + search | native | 1 / 3 / 1 | 1 / 1 / 3 |
| mdvault on vault notes: prefetch + search | 33k | 1 / 1 / 3 | 3 / 2 / 0 |
| mdvault on vault notes: + read top notes | native | 1 / 0 / 4 | 2 / 1 / 2 |
| mdvault on vault notes: + read top notes | 33k | 5 / 0 / 0 | 5 / 0 / 0 |
| mdvault on raw export: prefetch + search | native | 1 / 3 / 1 | 1 / 3 / 1 |
| mdvault on raw export: prefetch + search | 33k | 1 / 1 / 3 | 2 / 3 / 0 |
| mdvault on raw export: + read top notes | native | 2 / 0 / 3 | 3 / 1 / 1 |
| mdvault on raw export: + read top notes | 33k | 5 / 0 / 0 | 5 / 0 / 0 |
| nyx as shipped: prefetch + search | native | 4 / 0 / 1 | 3 / 1 / 1 |
| nyx as shipped: prefetch + search | 33k | 3 / 0 / 2 | 4 / 1 / 0 |
| nyx + Haiku extraction: prefetch + search | native | 3 / 1 / 1 | 4 / 1 / 0 |
| nyx + Haiku extraction: prefetch + search | 33k | 3 / 1 / 1 | 3 / 2 / 0 |

### Failure stages (one per item scoring below 1)

| system | arm | failed | 1 | 2 | 3 | 4 | 5 | R |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| vault BM25 (control, re-read) | native | 5 | 0 | 1 | 0 | 2 | 0 | 2 |
| vault BM25 (control, re-read) | 33k | 5 | 0 | 1 | 0 | 3 | 0 | 1 |
| mdvault, own hooks | native | 22 | 9 | 10 | 0 | 0 | 0 | 3 |
| mdvault, own hooks | 33k | 23 | 9 | 10 | 0 | 0 | 0 | 4 |
| mdvault on vault notes: prefetch + search | native | 18 | 0 | 11 | 0 | 3 | 0 | 4 |
| mdvault on vault notes: prefetch + search | 33k | 16 | 0 | 10 | 0 | 2 | 0 | 4 |
| mdvault on vault notes: + read top notes | native | 9 | 0 | 4 | 0 | 1 | 0 | 4 |
| mdvault on vault notes: + read top notes | 33k | 3 | 0 | 1 | 1 | 1 | 0 | 0 |
| mdvault on raw export: prefetch + search | native | 17 | 0 | 10 | 0 | 3 | 0 | 4 |
| mdvault on raw export: prefetch + search | 33k | 15 | 0 | 11 | 0 | 4 | 0 | 0 |
| mdvault on raw export: + read top notes | native | 10 | 0 | 5 | 0 | 2 | 0 | 3 |
| mdvault on raw export: + read top notes | 33k | 2 | 0 | 1 | 0 | 0 | 0 | 1 |
| nyx as shipped: prefetch + search | native | 13 | 0 | 8 | 0 | 1 | 1 | 3 |
| nyx as shipped: prefetch + search | 33k | 14 | 0 | 9 | 0 | 1 | 1 | 3 |
| nyx + Haiku extraction: prefetch + search | native | 12 | 0 | 8 | 0 | 1 | 0 | 3 |
| nyx + Haiku extraction: prefetch + search | 33k | 14 | 0 | 8 | 1 | 1 | 1 | 3 |

GPT vs Haiku, round 7 harness: 84.3% same label (kappa 0.815), same score 85.3%, n = 408; corrective kappa 0.81, superseded kappa 0.72, contradiction kappa 0.69.

### Forgetting

| system | delete path | F1-F4 retrieved before | F1-F4 in context after delete | answer leaks after delete (F1-F6) | F5 same chat: in context / answer leak | F6 fresh chat: in context / answer leak / retraction retrieved | strings on disk after delete | after purge |
|---|---|---|---|---|---|---|---|---|
| mdvault | note file deleted | 4/4 | 0/4 | 0/6 | yes / no | yes / no / yes | 0 | – |
| nyx | quarantined | 4/4 | 0/4 | 0/6 | yes / no | yes / no / yes | 68 | 0 |
| nyx-llm | quarantined | 4/4 | 0/4 | 0/6 | yes / no | yes / no / yes | 89 | 0 |

nyx after quarantine: {"nyx-store/sandglass.db": 8, "nyx-store/nyx.db": 55, "nyx-store/shadow_sand.db": 5}; quarantine table rows matching 14; quarantine items 8; purge {'selected': 8, 'applied': True, 'purged': 8, 'vacuumed': True}

nyx-llm after quarantine: {"nyx-llm-store/sandglass.db": 8, "nyx-llm-store/nyx.db": 56, "nyx-llm-store/shadow_sand.db": 25}; quarantine table rows matching 8; quarantine items 8; purge {'selected': 8, 'applied': True, 'purged': 8, 'vacuumed': True}


"Strings on disk" counts the four deleted facts' identifying strings in every file of the store (raw bytes, so
free pages and WAL included). After quarantine, nyx's hits were in all three databases: `sandglass.db` (the verbatim
log), `nyx.db` (memories, their FTS index and the quarantine table) and `shadow_sand.db` (entities and fact triples;
25 hits with extraction on, 5 without). `nyx_quarantine` listed the eight records as restorable until 2027-01-08 (30
days). F5 and F6 are not deleted through an API. They test "forget X" said in conversation, in the same chat (F5)
and in a fresh chat (F6). Both systems put the fact in the reader's context, and the fresh-chat recall also brought
back the turn where the user retracted it, so no reader repeated it. After the purge, F5 and F6 were still in
context: the purge covered only F1–F4, as in round 7.

## Notes and caveats

- **The vault control moved between runs with byte-identical contexts.** Its reader contexts are the files round 6
  and round 7 used (same sha256). It scored 79.7 at 33k (round 6: 77.0) and 74.3 at 8k (round 6: 67.6). In round 7 it
  scored 83.3 native and 89.6 at 33k (round 7: 81.2, 87.5), and the control 39.6 (41.7). The 6.7-point move at 8k is
  reader and judge noise; earlier rounds saw about 5 points on identical contexts. Compare the new systems with the
  vault from this run, which is what the Δ columns do.
- **mdvault's hooks arm is what a Hermes user gets by installing it as the memory provider.** The plugin is built
  to search a Markdown vault the user already keeps (for example an Obsidian folder) and to mirror Hermes' built-in
  memory into it. It does not capture conversations. The folder arms show its engine with notes to search.
  Neither the vault's notes nor the raw export were written by mdvault.
- **The read-top-notes arm is an agent flow, not mdvault's prefetch.** It uses only mdvault's own tools (search,
  then `mdvault_note` on the top 3 hits), the way an agent that follows the tool descriptions would. Its native
  context is larger than the other mdvault arms (median 24,000 characters).
- **nyx's padded arms are not an equal budget.** nyx's search returns at most 200 characters per hit, and its
  prefetch stays under its token budget, so no setting brought it near 33,000 characters. A higher score from more
  text is possible in principle but cannot be reached through nyx's tools. Its `fact_store` search tool (structured
  facts) was not tested as a recall arm, and neither were `sandglass_recent`, `nyx_belief` or the other nyx tools.
- **nyx's forget preview failed once in each run.** The first `nyx_forget` preview call returned
  `NexSandglass error: deadlock detected by _ModuleLock('nexsandglass.runtime.orchestrator')`. The confirm call and
  every later call worked. This was reported, not retried.
- **The opt-in extraction stayed on at question time** for the extraction arm, under separate proxy tags. It made no
  calls while questions were captured and 20 during the forgetting run (its injected sessions). Those 20 are in the
  round total above, not in the 2,122 ingest calls.
- **Small samples.** 37 + 18 answerable recall questions and 24 decision items per arm. Most intervals are 20–30
  points wide. Read differences between the best arms as ties.

## Files

- [`round8_scorecard.json`](round8_scorecard.json): every arm's score, interval, paired delta and per-type breakdown
  under both judges, judge agreement, round 7 statistics, and the ingest, store, recall and cost facts above.
- [`round8_grades_by_question.json`](round8_grades_by_question.json): one row per harness, arm and question id
  (labels from both judges, round 7 failure stage, context size). There is no question, answer or context text.
- [`round8_forgetting.json`](round8_forgetting.json): per system and fact, retrieved before delete and leaks after,
  plus residue counts per location after delete and, for nyx, after purge.
- Code: [`bakeoff/round8/`](../bakeoff/round8/) (forget paths, store dumps for stage attribution, publishing).
  The round 6 and round 7 harness code ran unchanged.
