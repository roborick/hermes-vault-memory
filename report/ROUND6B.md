# Round 6b: plain markdown vault vs the same history as an OKF bundle

> **Model label corrected 2026-12-09.** This report first named the reader and judge `claude-haiku-4-5`. That is the model id the local proxy advertises. The proxy forwards every call to the Claude CLI's `haiku` alias, and the CLI's own cost report for every logged call matches Claude Haiku 5.5 list prices, not Haiku 4.5. The model that answered was Haiku 5.5. Scores are unchanged.

A Reddit reader asked: does **markdown with OKF** ([Open Knowledge Format](https://github.com/open-knowledge-format/open-knowledge-format/blob/527e81aff55992be21507e97004286789126f88c/SPEC.md),
v0.3, spec pinned at commit `527e81a`, SPEC.md sha256 `a1fcc51b…f3c6`) beat plain markdown? A format is not a retriever,
so this round holds the retriever, the reader, the judge and the questions fixed and changes only what is on disk.

Everything else is the same as [round 6](ROUND6.md):
- **Corpus:** 321 session notes, Nov 2 – Dec 7 2026.
- **Questions:** 62, the original 42 plus round 6's frozen 20 (N01–N20). 55 are answerable and 7 test abstention.
- **Retrieval:** vault BM25 (SQLite FTS5, title ×4, top 40 notes, best 6,000-char window each).
- **Reader budgets:** 8,000 and 33,000 characters.
- **Reader and judge:** Claude Haiku 5.5, with the same prompts.
- **Statistics:** bootstrap over questions (10,000 reps, seed 6), plus paired bootstrap and exact McNemar against the control at the same budget.

## Short version

- **The format by itself changes nothing.** Wrapping the same notes in OKF frontmatter and adding `index.md`/`log.md` (arm B) scores 65.5 against the control's 64.5 at 33k (paired +0.9, CI −5.5 to +8.2). At 8k it scores 51.8 against 57.3 (−5.5, CI −13.6 to +2.7). Neither difference is significant. BM25 returns nearly the same notes either way: 93% of the top 8 overlap.
- **A Haiku-distilled OKF wiki (C) did not beat the raw notes.** It scored 60.0 at 33k and 50.9 at 8k. Adding the raw sessions back (D, hybrid) gives 60.9 and 54.5. All four differences are −3 to −6 points against the control and inside the noise. The distilled wiki did best on the 20 new questions at 33k (C 50.0 against A 44.4), but did worse on decision/rule questions (66.7 against 94.4).
- **`log.md` did not help on changed facts.** At 33k the control, B, C and D each score 71.4 on the 7 changed-fact questions. Indexing `log.md` as a document (Clog) gives 50.0 at 33k and 57.1 at 8k. The distiller fixed C07 in every C/D arm, but it froze an older value for C02 (judged "stale").
- **Agent navigation from the root `index.md` (E) was far worse:** 19.1 on the distilled bundle and 31.8 on the wrapped raw notes, both significantly below the control. It also used about 4× the reader tokens and about 7× the latency. The navigator spent most of its 33,000-character budget paging through very long index files. On the distilled bundle, 226 of 357 opens were `index.md` pages and only 77 opened a concept.
- **[okf-agent-memory](https://github.com/okf-memory/okf-agent-memory)** (MIT, Go, v0.9.1, run offline) was the optional arm. Using its own BM25 as the retriever (F) scored 53.6 on the wrapped notes (B) and 56.4 on the hybrid bundle (D) at 33k. That is 8 to 12 points below the vault's FTS5 BM25 on the same files, significant on B. The tool itself worked as advertised.
- **Cost:** the wrapper (B) needs no LLM. The distilled bundle (C) took 452 Haiku calls and about 2.0M tokens including cache ($0.65 API-equivalent, $0 actual on the subscription). It produced 2,596 concept files, about 4× the vault's disk use.
- **Noise floor:** running the same control contexts again gives about ±5 points (see Caveats), which is about the size of every B, C and D effect.

Bottom line: OKF is a reasonable interchange format, and wrapping notes in it costs nothing and loses nothing. On this history and these questions it did not make recall better. Distilling notes into concept pages traded exact detail for summary, and naive index-first navigation was worse than search.

## Scores

Score = (correct + ½ partial) / 55 answerable × 100. "vs A" is a paired bootstrap against the control at the same budget; the navigation arms are compared with A@33k, since they have the same character budget. * means significant at 0.05. "McNemar arm/A" counts the questions only the arm got correct vs only the control.

| arm | what | score | 95% CI | orig 42 | new 20 | vs A [95% CI] | McNemar arm/A | changed-fact (7) | abstain | reader tok/q | latency s/q |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A@33k | control: vault as today | **64.5** | 54.5–74.5 | 74.3 | 44.4 | – | – | 71.4 | 7/7 | 14,047 | 2.3 |
| B@33k | OKF-wrapped raw | **65.5** | 54.5–75.5 | 73.0 | 50.0 | +0.9 [−5.5, +8.2] | 5/4 p=1.0 | 71.4 | 7/7 | 14,244 | 2.6 |
| C@33k | OKF distilled | 60.0 | 50.0–69.1 | 64.9 | 50.0 | −4.5 [−15.5, +5.5] | 6/12 p=0.24 | 71.4 | 7/7 | 15,471 | 2.1 |
| Clog@33k | C + log.md indexed | 60.0 | 50.9–69.1 | 62.2 | 55.6 | −4.5 [−14.5, +5.5] | 4/11 p=0.12 | 50.0 | 7/7 | 15,472 | 2.0 |
| D@33k | C + raw sessions | 60.9 | 50.0–71.8 | 67.6 | 47.2 | −3.6 [−13.6, +6.4] | 7/9 p=0.80 | 71.4 | 7/7 | 14,956 | 1.9 |
| F-B@33k | okf-agent-memory BM25 over B | 53.6 | 42.7–64.5 | 62.2 | 36.1 | −10.9 [−19.1, −2.7] * | 2/8 p=0.11 | 50.0 | 7/7 | 14,171 | 2.2 |
| F-D@33k | okf-agent-memory BM25 over D | 56.4 | 45.5–67.3 | 73.0 | 22.2 | −8.2 [−16.4, 0.0] | 2/7 p=0.18 | 71.4 | 7/7 | 14,548 | 2.0 |
| A@8k | control | **57.3** | 47.3–67.3 | 67.6 | 36.1 | – | – | 64.3 | 7/7 | 4,134 | 2.0 |
| B@8k | OKF-wrapped raw | 51.8 | 40.9–62.7 | 63.5 | 27.8 | −5.5 [−13.6, +2.7] | 7/8 p=1.0 | 50.0 | 7/7 | 4,213 | 2.4 |
| C@8k | OKF distilled | 50.9 | 40.9–60.9 | 60.8 | 30.6 | −6.4 [−17.3, +4.5] | 6/10 p=0.45 | 50.0 | 7/7 | 4,467 | 1.9 |
| Clog@8k | C + log.md indexed | 46.4 | 36.4–56.4 | 56.8 | 25.0 | −10.9 [−20.9, −0.9] * | 4/12 p=0.08 | 57.1 | 7/7 | 4,465 | 1.8 |
| D@8k | C + raw sessions | 54.5 | 43.6–65.5 | 64.9 | 33.3 | −2.7 [−14.5, +9.1] | 8/9 p=1.0 | 57.1 | 7/7 | 4,345 | 1.9 |
| F-B@8k | okf-agent-memory over B | 45.5 | 33.6–56.4 | 59.5 | 16.7 | −11.8 [−22.7, −1.8] * | 8/10 p=0.81 | 28.6 | 7/7 | 4,209 | 1.9 |
| F-D@8k | okf-agent-memory over D | 47.3 | 37.3–57.3 | 60.8 | 19.4 | −10.0 [−20.9, +1.8] | 7/13 p=0.26 | 57.1 | 7/7 | 4,243 | 1.7 |
| E-D@nav | navigate D from root index.md | 19.1 | 10.9–28.2 | 21.6 | 13.9 | −45.5 [−58.2, −31.8] * | 2/23 p<0.001 | 35.7 | 7/7 | 56,572 | 16.1 |
| E-B@nav | navigate B from root index.md | 31.8 | 21.8–42.7 | 31.1 | 33.3 | −32.7 [−45.5, −20.0] * | 2/19 p<0.001 | 21.4 | 7/7 | 57,450 | 20.8 |

Reader tokens are input (including cache) plus output for the reader call(s) only; judging is excluded and is the same for every arm. Latency is the reader's wall time per question. BM25 retrieval adds 2–7 ms (vault FTS5) or 126–294 ms (`okf search`, one process per query).

### By question type

| arm | exact identifier (13) | decision / rule (9) | people / approval (8) | changed fact (7) | paraphrase (10) | now (8) |
|---|---|---|---|---|---|---|
| A@33k | 69.2 | 94.4 | 62.5 | 71.4 | 25.0 | 68.8 |
| B@33k | 69.2 | 94.4 | 56.2 | 71.4 | 40.0 | 62.5 |
| C@33k | 69.2 | 66.7 | 50.0 | 71.4 | 35.0 | 68.8 |
| Clog@33k | 69.2 | 77.8 | 43.8 | 50.0 | 45.0 | 68.8 |
| D@33k | 73.1 | 66.7 | 56.2 | 71.4 | 40.0 | 56.2 |
| F-B@33k | 73.1 | 77.8 | 37.5 | 50.0 | 25.0 | 50.0 |
| F-D@33k | 69.2 | 88.9 | 62.5 | 71.4 | 15.0 | 31.2 |
| A@8k | 76.9 | 66.7 | 56.2 | 64.3 | 35.0 | 37.5 |
| B@8k | 73.1 | 66.7 | 56.2 | 50.0 | 30.0 | 25.0 |
| C@8k | 65.4 | 72.2 | 50.0 | 50.0 | 25.0 | 37.5 |
| Clog@8k | 61.5 | 66.7 | 37.5 | 57.1 | 15.0 | 37.5 |
| D@8k | 69.2 | 88.9 | 37.5 | 57.1 | 20.0 | 50.0 |
| F-B@8k | 73.1 | 50.0 | 75.0 | 28.6 | 20.0 | 12.5 |
| F-D@8k | 65.4 | 66.7 | 50.0 | 57.1 | 15.0 | 25.0 |
| E-D@nav | 34.6 | 0.0 | 12.5 | 35.7 | 25.0 | 0.0 |
| E-B@nav | 53.8 | 22.2 | 12.5 | 21.4 | 25.0 | 43.8 |

With 7–13 questions per type, one question moves a cell by 4–14 points. Read the rows as direction only.

### The 7 changed-fact questions (does `log.md` help?)

| arm | C01 | C02 | C03 | C04 | C05 | C06 | C07 |
|---|---|---|---|---|---|---|---|
| A@33k | correct | correct | correct | partial | correct | partial | wrong |
| B@33k | correct | correct | correct | partial | correct | partial | wrong |
| C@33k | correct | stale | partial | partial | correct | correct | correct |
| Clog@33k | correct | wrong | partial | wrong | partial | partial | correct |
| D@33k | correct | stale | correct | partial | correct | partial | correct |
| F-D@33k | correct | correct | correct | partial | correct | partial | wrong |
| A@8k | partial | correct | correct | partial | correct | partial | missed |
| B@8k | correct | partial | partial | wrong | correct | partial | missed |
| C@8k | partial | stale | partial | wrong | correct | partial | correct |
| Clog@8k | correct | stale | partial | wrong | correct | partial | correct |
| D@8k | correct | stale | wrong | partial | correct | partial | correct |
| E-D@nav | correct | missed | missed | missed | correct | partial | wrong |
| E-B@nav | partial | correct | missed | missed | missed | missed | missed |

Neither form of `log.md` helped:
- **Spec-conformant consumers.** A conformant consumer does not treat `log.md` as a concept (SPEC §3.1), so BM25 never indexes it in B, C or D. The navigator could open it, and did: the raw-notes navigator (E-B) opened `log.md` 198 times, and E-D opened it 46 times. Neither navigator improved.
- **Clog.** Clog is the "what if you search `log.md` too" variant. Each fact in its log line is dated and tagged "Change" with what it replaced. It changed the changed-fact score from 71.4 to 50.0 at 33k, and from 50.0 to 57.1 at 8k. The log is one 915 KB file, so BM25 surfaces one 6,000-character window of it, and that window crowds a concept page out of the budget.

What did matter was distillation:
- **C07 fixed.** The raw notes never put the old and new value for C07 side by side, and every C/D arm gets it right.
- **C02 broken.** For C02 the distiller wrote the older value into the concept page's "Current state", and every C/D arm answers with that stale value.

## What each arm is

- **A (control).** Round 6's vault as a byte copy (321 notes, 1.6 MB), indexed the way the vault plugin does: frontmatter stripped, title ×4. Its contexts are byte-identical to round 6's `vault@pad` capture (62/62).
- **B (OKF-wrapped raw).** No LLM. Each note keeps its body byte-for-byte under OKF frontmatter, plus a short `## Links` footer. The footer links up to the month index and to other sessions of the same Kanban task.
  - **Frontmatter:** `type` (Chat Session / Kanban Worker Session / Knowledge Note), `title`, `description` (first line of the note's reason, task body or first user turn), `tags` (kind plus regex project areas, task id), `generated: {by, at}` and `sources`.
  - **No `timestamp` field.** v0.3 has none: v0.1 had `timestamp`, and v0.2 replaced it with `generated.at`. The session start time goes in `generated.at`.
  - **Navigation files:** root `index.md` (`okf_version: "0.3"`), `sessions/index.md`, one `index.md` per month listing each session under its day, and `log.md` listing sessions by day, newest first.
  - **Indexing:** the whole file is indexed and shown, frontmatter included, because that is what an OKF consumer sees. `index.md` and `log.md` are not indexed.
- **C (OKF distilled).** Haiku reads each session note once. It never sees the questions.
  - **Extraction:** it pulls out up to 20 dated facts about projects, decisions, people, PRs/tasks, rules and systems. It keeps identifiers verbatim and marks what a fact replaced.
  - **Merging:** names are merged deterministically, then by Haiku per type. Entities with 2 or more facts (399 of 2,596) get a Haiku-written description, "Current state" and "Changes" section; the rest are written deterministically.
  - **Each concept page** has OKF frontmatter, with `sources` pointing at the session files. Its body is a description, "Current state", "Changes", a dated "Timeline" with a footnote back to each source session, and "Related" links to the concepts that co-occur most.
  - **Navigation files:** a root index, one `index.md` per type, and a `log.md` with one dated **Creation** / **Update** / **Change** line per fact, newest first.
- **D (hybrid).** C plus B's sessions in one bundle, so the concepts' source links resolve.
- **E (agent navigation).** No BM25.
  - **Start:** the reader starts with the root `index.md`.
  - **Actions:** each turn it either opens a path (6,000 characters at a chosen offset; a directory opens its `index.md`) or answers.
  - **Caps:** 12 opens and 33,000 characters in total, then one forced answer. The character cap was the one that bound: it used 6.8 opens per question on D and 6.5 on B.
  - **Prompt:** the same reader system prompt as every other arm, plus the navigation rules.
- **F (okf-agent-memory).** `okf search <q> <bundle> --scope project --limit 40 --json` from release v0.9.1. Its own ranking is rendered the same way as the other arms (the best 6,000-character window of each hit).

## Conformance

| bundle | official `validate.py` (spec repo @527e81a) | `okf validate` (okf-agent-memory v0.9.1) |
|---|---|---|
| B | conformant: 326 files, 0 errors, 2 warnings (1 relative link inside a session's own text, 1 `[^,]` footnote-like string in a chat) | Conformant, 0 errors |
| C | conformant: 2,604 files, 0 errors, 5,811 warnings (all W115/W116: links and `sources` to session files that only exist in D; SPEC §6.1 says consumers MUST accept broken links) | Conformant, 0 errors |
| D | conformant: 2,928 files, 0 errors, 2 warnings (the same two as B) | Conformant, 0 errors |

Every concept file has frontmatter with a `type`, which is the spec's minimum.

## Build cost, disk and latency

| | A | B | C | D |
|---|---|---|---|---|
| LLM calls to build | 0 | 0 | 452 (321 extract, 12 canonicalize, 119 synthesize) | same as C |
| build tokens (input incl. cache + output) | 0 | 0 | 2.0M (1.18M input excl. cache, 0.82M output) | same as C |
| build wall time | <1 s | <1 s | 27 min wall at concurrency 3 (19 extract + 3 canonicalize + 5 synthesize; 74 min of summed call time) | +<1 s |
| API-equivalent $ | 0 | 0 | 0.65 | 0.65 |
| markdown files / bytes | 321 / 1.61 MB | 326 / 1.89 MB | 2,604 / 6.31 MB | 2,928 / 8.20 MB |
| `du` incl. FS overhead | 2.1 MB | 2.4 MB | 11.8 MB | 14.2 MB |
| FTS5 index | 2.8 MB | 3.1 MB | 9.3 MB | 12.9 MB |
| BM25 recall, mean | 5.2 ms | 6.4 ms | 2.0 ms | 3.3 ms |

The whole round used 3,145 Haiku calls and 18.5M tokens including cache ($4.05 API-equivalent at list price, $0 actual). The Claude subscription ran through a dedicated local proxy.

## okf-agent-memory: vetting

- **Source:** [okf-memory/okf-agent-memory](https://github.com/okf-memory/okf-agent-memory), MIT, Go, commit `3e9d4c8`. The release asset `okf-darwin-arm64` v0.9.1 matched its published sha256 `3d46b23c…6f1`.
- **Network:** the binary has network code for a hub, a registry and sync. Searches ran under `sandbox-exec` with outbound network denied and writes confined to the run directory. `search` and `validate` worked with no network, and `search` wrote nothing.
- **Spec version:** it targets OKF v0.2. It read and validated our v0.3 bundles without errors.
- **Retrieval:** its BM25 weights title, description, tags, id and body. On these bundles it did worse than the vault's FTS5 BM25 over the same files. The gap is biggest on the 20 new questions: 36.1 on B and 22.2 on D, against 50.0 and 47.2 with FTS5. It is a real, local, open-source tool, not a wrapper around a hosted service.

## Caveats

- **The noise floor is about ±5 points.** The control here reuses round 6's exact contexts (byte-identical), but the reader is re-sampled. On the 55 answerable questions, round 6 scored 69.1 at 33k and this round 64.5; at 8k, 55.5 vs 57.3. Only 45 and 37 of 55 labels matched. Every B, C and D effect is about this size.
- **One distiller design.** C is one reasonable LLM-wiki design: per-session extraction, then merge and synthesize. A design that rewrites concepts incrementally, or uses a bigger model, could do better, at a higher build cost.
- **E tests one index layout.** C's type indexes are flat lists of 300–800 entries (70–160 KB each), so most of the 33,000-character budget went on paging through them. A deeper index hierarchy, or a navigator allowed a search tool, would likely do much better. Without search, though, the "progressive disclosure" layout cost 4× the tokens and lost about 33–45 points on this history.
- **Small question set.** One user, 55 answerable questions, 7 abstention questions. Changed-fact results rest on 7 questions.

## Reproduce

Scripts are in [`bakeoff/round6b/`](../bakeoff/round6b/): `build_ab.py`, `distill.py` (`extract`, `canon`, `synth`, `write`), `capture_ab.py`, `capture_f.py`, `nav.py` and `r6b_stats.py`. Reading and judging reuse `bakeoff/round6/r6_read.py` unchanged. Every grade is in [`round6b_grades_by_question.json`](round6b_grades_by_question.json), and the full scorecard (CIs, paired tests, per-type scores, cost, disk, conformance) is in [`round6b_scorecard.json`](round6b_scorecard.json). The bundles themselves are not published, because they are built from private session history.
