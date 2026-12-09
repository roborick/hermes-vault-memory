# Round 6: fairness checks

> **Model label corrected 2026-12-09.** This report first named the reader and judge `claude-haiku-4-5`. That is the model id the local proxy advertises. The proxy forwards every call to the Claude CLI's `haiku` alias, and the CLI's own cost report for every logged call matches Claude Haiku 5.5 list prices, not Haiku 4.5. The model that answered was Haiku 5.5. Scores are unchanged.

Critics of rounds 1–5b raised fair points. The vault gave the reader far more text than most systems. The
questions were written by someone who knew the vault. One Haiku model was both the reader and the only judge. And
"±7 points" was a guess, not a measured interval. This round tests each of those points. The corpus, harness and
original 42 questions are the same as in rounds 3–5b, and the reader and judge are still Claude Haiku 5.5.

## Short version

- **Same context budget.** At 8,000 characters the vault falls from 77.0 to **67.6** and stays first. At 33,000 it
  scores **77.0**, and MemBukkit and Holographic's `fact_store` tool both reach **73.0**. At both budgets the vault's
  lead over the next five or six systems is **inside the noise**: the paired 95% intervals all cross zero. The vault
  is tied with the best of the rest, not clearly ahead of it. It is still never significantly *behind* anything.
- **New, harder questions.** We wrote 20 new questions with no shared wording and frozen hashes. Every system did
  poorly on them (scores of about 30–58), and no system is significantly ahead of the vault. On paraphrased questions
  the vault scores **30** at its own depth. Hindsight's `reflect` answer scores **65** on them, the best of any system.
  This is the vault's weak spot.
- **Second judge.** We regraded 5,928 answers with GPT (`gpt-6.1-sol`). It gave the same label as Haiku on 77% of
  them (Cohen's κ 0.71). GPT is more lenient: it scores every system about 10 points higher. Rankings barely move:
  Spearman 0.96–0.99 in every round from 3 to 5b, with the same top system each time.
- **Real error bars.** The bootstrap 95% interval on one score is about **±11 points**, not ±7. Of 94 arms from
  rounds 3–5b, 70 are significantly below the same-round vault, none are above it, and 24 cannot be told apart from it.
- **LongMemEval-S** (public, all 500 questions, Haiku reader): vault BM25 **79.0%** QA, `session_search` 78.2%,
  ripgrep 73.2%, agentsview 71.2%. The vault also has the best recall@5, at 97.0% for any gold session.
- **Longer history: not possible.** Hermes on this machine only goes back 38 days, and the corpus already covers them.
- **Digest notes** did not fix the vault's changed-fact weakness. BM25 rarely retrieves them.
- **Live Honcho first-chat delay** is no longer a problem: p50 0.30 s and max 0.99 s, against a 2.0 s budget.
  We recommend no change.

**Correction (round 6c).** The first version of this report said Brutha was not re-run because "the email-gated
download did not arrive in time". That was wrong. Its binary had been deleted after round 5, but the owner re-fetched the
same binary (Brutha Solo v1.0.2, sha256 `1c098299…`) and handed it over at 14:30 ET, more than an hour before this
round was published at 15:46. We overlooked that handover note. Round 6c has since run Brutha with the same method,
and its rows, marked ⁶ᶜ, are now in items 1a, 1b and 3a–3c. Details are in [ROUND6C.md](ROUND6C.md). In short: 62.2
at 8k, 67.6 at 33k and 47.2 on the new questions. None of these is significantly different from the vault.

Not done, with reasons: **Item 7's** rerun had no older history to use. **LongMemEval** covers
only the four LLM-free systems (reasons in item 6). **Hindsight on local models** (separate AWS task) had not finished
when this round was published, so it is not included.

## Setup

- **Corpus and questions.** The same 375-episode corpus and 42 frozen questions as rounds 3–5b, plus 20 new ones (item
  3). The corpus has the same sha256 (`17fe023c…`).
- **Reader and judge.** Claude Haiku 5.5, using the same reader and judge prompts as rounds 3–5b. Calls went through
  a Claude subscription on a dedicated local proxy (127.0.0.1, not the live one). Score = (correct + ½ partial) /
  answerable questions: 37 for the original set, 18 for the new one. Trick questions are counted separately.
- **Intervals.** 95% intervals come from 10,000 bootstrap resamples of questions (seed 6). "Δ vs vault" is a paired
  bootstrap on the same questions, and the p column is its two-sided p. McNemar is the exact test on fully-correct
  answers.
- **Re-built systems.** The round-5 Holographic and Uteke stores, and the round-5b MemBukkit store, had been deleted.
  We rebuilt them from the same pinned sources and settings. The Holographic fact store got 2,306 facts stored and 46
  refused, the same as round 5. Uteke replayed the same 978 `remember` calls with 0 errors. MemBukkit 0.1.1 used
  distiller `MAX_TURN_CHARS=4000` and made 321 distiller calls. The Uteke config file had also been deleted, so we
  rewrote it from the round-5 notes, which is a small deviation. Hindsight reused the round-3 store unchanged, and its
  round-6 P01 context matched round 3. The vault and ripgrep contexts on the 42 questions are byte-identical to round
  4. The agentsview contexts are identical too, except for the local web-UI port number in each hit's URL.

## Item 1: equal context budget

We captured each system's retrieved context once and cut it to a fixed size, keeping the order the system returned
it in. For the 33,000-character budget, systems whose default output is shorter were asked for more, using their own
depth setting and the same ranking: vault and ripgrep top 40 instead of 8, `session_search` limit 40, agentsview 10
sessions, Hindsight `recall_max_tokens` 16,000, Holographic and Uteke limit 100, MemBukkit `top_k` 50, Brutha
`limit` 50 (round 6c). Two system
types could not be padded:

¹ **Fixed-size auto-recall.** Holographic's prefetch injects about 1,600 characters whatever you ask for. Hindsight's
default auto-recall returns nothing on a new chat's first turn: it does not wait, so `recall_sync` is false. Both
are shown at their real size, and the 33k column cannot help them.

**MemBukkit** returns its `top_k` hits sorted by date, oldest first, not by relevance. Cutting a deep reply "in the
order returned" therefore keeps the oldest facts, so that arm scores near 0. We show it for completeness. The fair
MemBukkit arm asks with the largest `top_k` whose reply fits the budget, so MemBukkit's own relevance ranking chooses
what goes in. That gave `top_k` 2 at 8k (median) and `top_k` 8 at 33k.

Hindsight's own `reflect` answer does not pass through the reader, so a budget does not apply to it. It scored
**73.0** on these 42 questions in round 3.

⁶ᶜ **Brutha** was added after publication, in round 6c ([ROUND6C.md](ROUND6C.md)). It used the same captures, cuts,
reader, judges and statistics as everything else here. Its ranking changes with `limit`: the top 10 hits at `limit` 50
match the top 10 at `limit` 10 for only 4 of 62 questions. So ROUND6C.md also reports its default-depth reply cut to
8k (60.8), next to the row above, which follows this round's rule.

#### Item 1a: 42 original questions, every system cut to 8,000 characters

| System | Score | 95% CI | Δ vs vault (95% CI) | p (paired bootstrap) | McNemar p | Exact IDs (13) | Decisions (9) | People (8) | Changed (7) | Trick | Context chars p50 | 2nd judge (GPT) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **Vault export + BM25** | **67.6** | 56.8–78.4 | – | – | – | 76.9 | 83.3 | 50.0 | 50.0 | 5/5 | 8,000 | 81.1 |
| Holographic `fact_store` tool | **63.5** | 52.7–74.3 | -4.1 (-14.9 to +8.1) | 0.537 | 0.549 | 61.5 | 83.3 | 62.5 | 42.9 | 5/5 | 8,000 | 71.6 |
| Hermes `session_search` | **63.5** | 51.4–74.3 | -4.1 (-14.9 to +6.8) | 0.513 | 1.000 | 73.1 | 66.7 | 50.0 | 57.1 | 5/5 | 8,000 | 68.9 |
| MemBukkit `memory_search` (largest top_k that fits) | **62.2** | 51.4–71.6 | -5.4 (-18.9 to +8.1) | 0.492 | 0.388 | 57.7 | 77.8 | 43.8 | 71.4 | 5/5 | 6,968 | 74.3 |
| Brutha `memory_search` (vault notes imported, hits only) ⁶ᶜ | **62.2** | 50.0–74.3 | -5.4 (-17.6 to +6.8) | 0.428 | 1.000 | 69.2 | 83.3 | 43.8 | 42.9 | 4/5 | 8,000 | 71.6 |
| agentsview (FTS) | **59.5** | 47.3–70.3 | -8.1 (-20.3 to +4.1) | 0.254 | 0.549 | 57.7 | 83.3 | 37.5 | 57.1 | 5/5 | 8,000 | 68.9 |
| Plain .md + ripgrep | **59.5** | 48.6–70.3 | -8.1 (-18.9 to +4.1) | 0.198 | 0.344 | 73.1 | 61.1 | 43.8 | 50.0 | 5/5 | 8,000 | 68.9 |
| Uteke `uteke_recall` tool | **54.1** | 41.9–64.9 | -13.5 (-27.0 to +0.0) | 0.062 | 0.210 | 34.6 | 61.1 | 68.8 | 64.3 | 5/5 | 8,000 | 58.1 |
| Hindsight auto-recall (`recall_sync: true`) | **47.3** | 33.8–59.5 | -20.3 (-37.8 to -2.7) | 0.032 | 0.238 | 46.2 | 50.0 | 43.8 | 50.0 | 5/5 | 8,000 | 52.7 |
| Hindsight `hindsight_recall` tool | **45.9** | 35.1–56.8 | -21.6 (-35.1 to -6.8) | 0.006 | 0.035 | 46.2 | 55.6 | 25.0 | 57.1 | 5/5 | 8,000 | 59.5 |
| Holographic auto-recall (fact store) ¹ | **41.9** | 29.7–55.4 | -25.7 (-41.9 to -9.5) | 0.002 | 0.077 | 38.5 | 44.4 | 43.8 | 42.9 | 5/5 | 1,630 | 41.9 |
| MemBukkit `memory_search` (cut in returned order) | **4.1** | 0.0–10.8 | -63.5 (-74.3 to -52.7) | <0.001 | <0.001 | 0.0 | 16.7 | 0.0 | 0.0 | 5/5 | 8,000 | 4.1 |
| Hindsight auto-recall (defaults) ¹ | **1.4** | 0.0–4.1 | -66.2 (-77.0 to -55.4) | <0.001 | <0.001 | 0.0 | 0.0 | 6.2 | 0.0 | 5/5 | 21 | 0.0 |

#### Item 1b: 42 original questions, every system cut or padded to 33,000 characters

| System | Score | 95% CI | Δ vs vault (95% CI) | p (paired bootstrap) | McNemar p | Exact IDs (13) | Decisions (9) | People (8) | Changed (7) | Trick | Context chars p50 | 2nd judge (GPT) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **Vault export + BM25** | **77.0** | 66.2–86.5 | – | – | – | 69.2 | 88.9 | 68.8 | 85.7 | 5/5 | 33,000 | 89.2 |
| Holographic `fact_store` tool | **73.0** | 62.2–83.8 | -4.1 (-16.2 to +8.1) | 0.600 | 1.000 | 80.8 | 77.8 | 50.0 | 78.6 | 5/5 | 33,000 | 81.1 |
| MemBukkit `memory_search` (largest top_k that fits) | **73.0** | 63.5–81.1 | -4.1 (-13.5 to +5.4) | 0.471 | 0.388 | 65.4 | 88.9 | 56.2 | 85.7 | 5/5 | 29,165 | 83.8 |
| agentsview (FTS) | **70.3** | 58.1–81.1 | -6.8 (-18.9 to +4.1) | 0.306 | 0.754 | 80.8 | 83.3 | 43.8 | 64.3 | 5/5 | 33,000 | 78.4 |
| Hermes `session_search` | **68.9** | 55.4–81.1 | -8.1 (-18.9 to +2.7) | 0.177 | 1.000 | 73.1 | 72.2 | 56.2 | 71.4 | 5/5 | 33,000 | 78.4 |
| Uteke `uteke_recall` tool | **68.9** | 58.1–78.4 | -8.1 (-18.9 to +1.4) | 0.141 | 0.125 | 46.2 | 88.9 | 68.8 | 85.7 | 5/5 | 33,000 | 74.3 |
| Brutha `memory_search` (vault notes imported, hits only) ⁶ᶜ | **67.6** | 56.8–77.0 | -9.5 (-20.3 to +1.4) | 0.100 | 0.109 | 73.1 | 72.2 | 62.5 | 57.1 | 5/5 | 33,000 | 78.4 |
| Plain .md + ripgrep | **63.5** | 51.4–74.3 | -13.5 (-27.0 to -1.4) | 0.041 | 0.146 | 76.9 | 55.6 | 50.0 | 64.3 | 5/5 | 33,000 | 75.7 |
| Hindsight `hindsight_recall` tool | **54.1** | 43.2–64.9 | -23.0 (-33.8 to -13.5) | <0.001 | 0.002 | 46.2 | 72.2 | 43.8 | 57.1 | 5/5 | 33,000 | 64.9 |
| Hindsight auto-recall (`recall_sync: true`) | **44.6** | 32.4–56.8 | -32.4 (-45.9 to -18.9) | <0.001 | 0.004 | 38.5 | 55.6 | 31.2 | 57.1 | 5/5 | 33,000 | 51.4 |
| Holographic auto-recall (fact store) ¹ | **41.9** | 29.7–55.4 | -35.1 (-48.6 to -21.6) | <0.001 | <0.001 | 38.5 | 44.4 | 43.8 | 42.9 | 5/5 | 1,630 | 37.8 |
| MemBukkit `memory_search` (cut in returned order) | **13.5** | 4.1–24.3 | -63.5 (-75.7 to -50.0) | <0.001 | <0.001 | 3.8 | 27.8 | 12.5 | 14.3 | 5/5 | 33,000 | 12.2 |
| Hindsight auto-recall (defaults) ¹ | **1.4** | 0.0–4.1 | -75.7 (-85.1 to -64.9) | <0.001 | <0.001 | 0.0 | 0.0 | 6.2 | 0.0 | 5/5 | 21 | 2.7 |


**What it shows.** Equal budgets narrow the vault's lead but don't reverse it. At 8k every system loses points,
and the vault loses about as many as the others: −9.4, against −4 to −15 for the rest (Hindsight's auto-recall stays flat). It stays first at both budgets, but the
next five or six systems are within its error bars (Brutha, added in round 6c, is in that group at both budgets). Only these are significantly behind it: Hindsight's tool and
auto-recall, Holographic's auto-recall, ripgrep at 33k, and the two degenerate arms. Uteke at 8k is right on the edge. The "vault wins because it reads
more" critique is half right: the gap over the *best* other systems was never significant to begin with. The second
judge gives the same order at the top.

## Item 3: 20 new frozen questions

We wrote 20 questions from the corpus before running any system on them:

- 10 paraphrased questions that share no wording with the notes ("what was I worried about with X").
- 8 "what is true now" questions.
- 2 trick questions.

The sha256 of the question file was committed and pushed in `round6/questions_r6_hash.json` 
before any system saw them. It was pushed on Dec 8 at 12:16 ET as `8de3071`. For the publishing rules it was re-authored as `03a1422` with the original date. The tree, and so the hash, are identical. The question text stays private, because it comes from client work. Scores are out of
18 answerable questions, so one question is worth 5.6 points and the intervals are wide.

#### Item 3a: 20 new questions, each system at its own default depth

| System | Score | 95% CI | Δ vs vault (95% CI) | p (paired bootstrap) | McNemar p | Paraphrase (10) | True now (8) | Trick | Context chars p50 | 2nd judge (GPT) |
|---|---|---|---|---|---|---|---|---|---|---|
| MemBukkit `memory_search` (top_k 10, as returned) | **58.3** | 38.9–77.8 | +11.1 (-2.8 to +25.0) | 0.191 | 0.625 | 50.0 | 68.8 | 2/2 | 30,208 | 47.2 |
| Uteke `uteke_recall` tool | **52.8** | 33.3–72.2 | +5.6 (-16.7 to +27.8) | 0.720 | 0.688 | 35.0 | 75.0 | 2/2 | 21,569 | 44.4 |
| Hindsight auto-recall (`recall_sync: true`) | **47.2** | 30.6–63.9 | +0.0 (-22.2 to +25.0) | 1.000 | 0.688 | 40.0 | 56.2 | 2/2 | 21,251 | 41.7 |
| **Vault export + BM25** | **47.2** | 27.8–66.7 | – | – | – | 30.0 | 68.8 | 2/2 | 38,769 | 55.6 |
| Brutha `memory_search` (vault notes imported, hits only) ⁶ᶜ | **47.2** | 25.0–66.7 | +0.0 (-19.4 to +19.4) | 1.000 | 1.000 | 35.0 | 62.5 | 2/2 | 53,513 | 44.4 |
| Holographic `fact_store` tool | **44.4** | 25.0–63.9 | -2.8 (-22.2 to +16.7) | 0.891 | 1.000 | 30.0 | 62.5 | 2/2 | 10,838 | 52.8 |
| Hermes `session_search` | **44.4** | 25.0–63.9 | -2.8 (-22.2 to +16.7) | 0.905 | 1.000 | 40.0 | 50.0 | 2/2 | 60,825 | 27.8 |
| agentsview (FTS) | **36.1** | 16.7–55.6 | -11.1 (-33.3 to +13.9) | 0.425 | 1.000 | 30.0 | 43.8 | 2/2 | 25,334 | 36.1 |
| Plain .md + ripgrep | **36.1** | 16.7–55.6 | -11.1 (-33.3 to +11.1) | 0.383 | 1.000 | 35.0 | 37.5 | 2/2 | 42,611 | 36.1 |
| Hindsight `hindsight_recall` tool | **36.1** | 22.2–52.8 | -11.1 (-33.3 to +13.9) | 0.428 | 0.219 | 30.0 | 43.8 | 2/2 | 21,619 | 33.3 |
| Hindsight auto-recall (defaults) ¹ | **11.1** | 0.0–27.8 | -36.1 (-58.3 to -11.1) | 0.005 | 0.219 | 0.0 | 25.0 | 2/2 | 21 | 11.1 |
| Holographic auto-recall (fact store) ¹ | **11.1** | 0.0–25.0 | -36.1 (-55.6 to -16.7) | <0.001 | 0.062 | 5.0 | 18.8 | 2/2 | 1,161 | 19.4 |

#### Item 3b: 20 new questions at 8,000 characters

| System | Score | 95% CI | Δ vs vault (95% CI) | p (paired bootstrap) | McNemar p | Paraphrase (10) | True now (8) | Trick | Context chars p50 | 2nd judge (GPT) |
|---|---|---|---|---|---|---|---|---|---|---|
| Uteke `uteke_recall` tool | **50.0** | 30.6–69.4 | +19.4 (-2.8 to +41.7) | 0.133 | 0.375 | 20.0 | 87.5 | 2/2 | 8,000 | 50.0 |
| Hindsight auto-recall (`recall_sync: true`) | **41.7** | 22.2–61.1 | +11.1 (-11.1 to +30.6) | 0.374 | 1.000 | 20.0 | 68.8 | 2/2 | 8,000 | 38.9 |
| MemBukkit `memory_search` (largest top_k that fits) | **36.1** | 19.4–55.6 | +5.6 (-11.1 to +22.2) | 0.609 | 1.000 | 45.0 | 25.0 | 2/2 | 6,305 | 33.3 |
| Plain .md + ripgrep | **33.3** | 13.9–55.6 | +2.8 (-16.7 to +25.0) | 0.892 | 1.000 | 20.0 | 50.0 | 2/2 | 8,000 | 30.6 |
| Hindsight `hindsight_recall` tool | **33.3** | 19.4–50.0 | +2.8 (-8.3 to +13.9) | 0.810 | 0.500 | 20.0 | 50.0 | 2/2 | 8,000 | 38.9 |
| Holographic `fact_store` tool | **33.3** | 13.9–55.6 | +2.8 (-16.7 to +22.2) | 0.863 | 1.000 | 25.0 | 43.8 | 2/2 | 8,000 | 41.7 |
| Hermes `session_search` | **33.3** | 16.7–50.0 | +2.8 (-13.9 to +16.7) | 0.850 | 1.000 | 35.0 | 31.2 | 2/2 | 8,000 | 27.8 |
| Brutha `memory_search` (vault notes imported, hits only) ⁶ᶜ | **33.3** | 16.7–50.0 | +2.8 (-13.9 to +16.7) | 0.844 | 1.000 | 30.0 | 37.5 | 2/2 | 8,000 | 33.3 |
| **Vault export + BM25** | **30.6** | 13.9–50.0 | – | – | – | 30.0 | 31.2 | 2/2 | 8,000 | 27.8 |
| agentsview (FTS) | **22.2** | 8.3–38.9 | -8.3 (-25.0 to +5.6) | 0.380 | 0.500 | 25.0 | 18.8 | 2/2 | 8,000 | 22.2 |
| Holographic auto-recall (fact store) ¹ | **19.4** | 5.6–36.1 | -11.1 (-36.1 to +11.1) | 0.422 | 0.625 | 10.0 | 31.2 | 2/2 | 1,161 | 13.9 |
| Hindsight auto-recall (defaults) ¹ | **0.0** | 0.0–0.0 | -30.6 (-50.0 to -13.9) | <0.001 | 0.125 | 0.0 | 0.0 | 2/2 | 21 | 0.0 |
| MemBukkit `memory_search` (cut in returned order) | **0.0** | 0.0–0.0 | -30.6 (-50.0 to -11.1) | <0.001 | 0.125 | 0.0 | 0.0 | 2/2 | 8,000 | 0.0 |

#### Item 3c: 20 new questions at 33,000 characters

| System | Score | 95% CI | Δ vs vault (95% CI) | p (paired bootstrap) | McNemar p | Paraphrase (10) | True now (8) | Trick | Context chars p50 | 2nd judge (GPT) |
|---|---|---|---|---|---|---|---|---|---|---|
| Holographic `fact_store` tool | **58.3** | 38.9–77.8 | +5.6 (-5.6 to +19.4) | 0.569 | 1.000 | 40.0 | 81.2 | 2/2 | 33,000 | 52.8 |
| Uteke `uteke_recall` tool | **55.6** | 36.1–75.0 | +2.8 (-19.4 to +27.8) | 0.931 | 1.000 | 35.0 | 81.2 | 2/2 | 33,000 | 63.9 |
| **Vault export + BM25** | **52.8** | 30.6–75.0 | – | – | – | 45.0 | 62.5 | 2/2 | 33,000 | 50.0 |
| Brutha `memory_search` (vault notes imported, hits only) ⁶ᶜ | **47.2** | 25.0–69.4 | -5.6 (-25.0 to +13.9) | 0.660 | 1.000 | 40.0 | 56.2 | 2/2 | 33,000 | 38.9 |
| Hindsight `hindsight_recall` tool | **44.4** | 27.8–61.1 | -8.3 (-33.3 to +19.4) | 0.580 | 0.289 | 35.0 | 56.2 | 2/2 | 33,000 | 41.7 |
| Hindsight auto-recall (`recall_sync: true`) | **41.7** | 25.0–61.1 | -11.1 (-36.1 to +13.9) | 0.472 | 0.219 | 30.0 | 56.2 | 2/2 | 33,000 | 47.2 |
| Hermes `session_search` | **41.7** | 22.2–61.1 | -11.1 (-30.6 to +5.6) | 0.286 | 0.250 | 30.0 | 56.2 | 2/2 | 33,000 | 47.2 |
| MemBukkit `memory_search` (largest top_k that fits) | **38.9** | 22.2–55.6 | -13.9 (-30.6 to +0.0) | 0.091 | 0.125 | 25.0 | 56.2 | 2/2 | 27,797 | 30.6 |
| agentsview (FTS) | **30.6** | 13.9–50.0 | -22.2 (-44.4 to +0.0) | 0.068 | 0.219 | 20.0 | 43.8 | 2/2 | 33,000 | 30.6 |
| Plain .md + ripgrep | **30.6** | 13.9–50.0 | -22.2 (-44.4 to +0.0) | 0.079 | 0.125 | 20.0 | 43.8 | 2/2 | 33,000 | 38.9 |
| Holographic auto-recall (fact store) ¹ | **19.4** | 5.6–36.1 | -33.3 (-55.6 to -8.3) | 0.013 | 0.070 | 10.0 | 31.2 | 2/2 | 1,161 | 11.1 |
| MemBukkit `memory_search` (cut in returned order) | **2.8** | 0.0–8.3 | -50.0 (-72.2 to -27.8) | <0.001 | 0.008 | 5.0 | 0.0 | 2/2 | 33,000 | 0.0 |
| Hindsight auto-recall (defaults) ¹ | **0.0** | 0.0–0.0 | -52.8 (-75.0 to -30.6) | <0.001 | 0.008 | 0.0 | 0.0 | 2/2 | 21 | 0.0 |

#### Item 3d: 20 new questions, the system's own answer

| System | Score | 95% CI | Δ vs vault (95% CI) | p (paired bootstrap) | McNemar p | Paraphrase (10) | True now (8) | Trick | Context chars p50 | 2nd judge (GPT) |
|---|---|---|---|---|---|---|---|---|---|---|
| Hindsight `reflect` (own answer) | **58.3** | 41.7–75.0 | – | – | – | 65.0 | 50.0 | 2/2 | 0 | 63.9 |


**What it shows.** These questions are much harder for everyone. No system is significantly ahead of the vault on
them at any budget. Only the two fixed-size auto-recall arms and the degenerate MemBukkit "cut in returned order" arm are significantly behind. On the 10 paraphrased
questions the vault scores 30 at its own depth and 45 at 33k. Hindsight's `reflect` scores 65 on them and
MemBukkit 50. On the 8 "true now" questions, Uteke's and Holographic's tools reach 81 at 33k, against the vault's
62.5. Both results point at the vault's known weaknesses: BM25 needs shared words, and it doesn't know which fact is
current. With only 10 and 8 questions, though, none of these gaps is statistically significant.

## Item 2: score by question type

Each of the original 42 questions has one type: 13 exact identifiers, 9 decisions/rules, 8 people/approvals, 7
changed facts and 5 trick. The tagging is published in [`round6_question_types.json`](round6_question_types.json).
The full table for every judged arm in rounds 3–5b is in the appendix. The pattern:

- **Exact identifiers** (IDs, versions, paths) are where text search does well. The vault, ripgrep,
  `session_search` and agentsview score 62–85 across rounds. Mem0, Mnemoteca, Holographic auto-recall and Uteke
  `remember` often lose the exact string and score 27–50.
- **Decisions and rules** are the easiest answerable type. The median for arms that score 60 or more overall is 78
  (range 56–94).
- **People and approvals** are the hardest answerable type for nearly everyone. The median for those arms is 56
  (range 38–81), and the vault gets 50–69.
- **Changed facts** split the systems. The vault gets 86–93 at its normal depth but only 50 at 8k, because the newest
  note is often not in the top one or two. At 33k, Uteke and MemBukkit reach 86, the same as the vault.
- **Trick:** every arm in rounds 3–6 abstained correctly on all 5 (2 of 2 on the new set).

## Item 4: second judge

We regraded every judged answer from rounds 3–6 with GPT (`gpt-6.1-sol` on the ChatGPT plan through Hermes'
`openai-codex` login, so subscriptions only). It used the same judge instructions and labels: 5,928 graded answers,
3,390 of them unique. A different model family judging changes the numbers like this:

| | Rounds 3–5b | Rounds 3–6 |
|---|---:|---:|
| Same label (7 labels) | 79.5% | 77.3% |
| Cohen's κ, 7 labels | 0.73 | 0.71 |
| Same points (1 / ½ / 0) | 80.9% | 79.2% |
| κ on points / linear-weighted | 0.70 / 0.79 | 0.67 / 0.78 |
| Unique answers only: same label / κ | 62.7% / 0.46 | 61.1% / 0.44 |

The unique-answer figures are lower because identical answers, mostly abstentions and easy hits, repeat across arms.
Answers that differ are the harder calls.

**GPT is more lenient.** It gave more "correct" where Haiku gave "partial", and it scores the round-3 vault 87.8
where Haiku gave 78.4. The shift is about the same for every system, so **rankings hardly change**:

| Round | Arms | Spearman ρ | Kendall τ | Top by Haiku | Top by GPT |
|---|---:|---:|---:|---|---|
| 3 | 30 | 0.986 | 0.94 | vault 78.4 | vault 87.8 |
| 4 | 35 | 0.961 | 0.87 | vault 73.0 | vault 85.1 |
| 5 | 24 | 0.978 | 0.93 | vault 78.4 | vault 89.2 |
| 5b | 7 | 0.964 | 0.90 | MemBukkit tuned 73.0 ¹ | MemBukkit tuned 83.8 |
| 6, 42 q at 8k | 12 | 0.940 | 0.87 | vault 67.6 | vault 81.1 |
| 6, 42 q at 33k | 12 | 0.982 | 0.97 | vault 77.0 | vault 89.2 |
| 6, new 20 at own depth | 11 | 0.787 | 0.67 | MemBukkit 58.3 | vault 55.6 |

¹ Tied with the vault control's 73.0.

The one place the judges disagree on the leader is the 20 new questions at each system's own depth. There every
score is within one or two questions of the next, so a different leader means little. The 8k and 33k tables above
also show the GPT score for every arm.

**Hand check.** A random sample of 30 answers was drawn for the owner to grade by hand: 15 where the judges disagree and 15
where they agree. It contains client data, so it is kept outside the repo.

## Item 5: real error bars

The "±7 points" used in rounds 2–5b was a rule of thumb. Measured by bootstrap, the 95% interval on a single
42-question score has a **median width of 21.6 points, or about ±11**. A gap between two systems on the *same*
questions is tighter, because the per-question noise is shared. That is why every table here gives a paired interval
and test against the vault rather than comparing the two intervals.

Across the 94 arms from rounds 3–5b, compared with the vault run in the same round:

- **70** are significantly below the vault (paired 95% interval entirely below zero).
- **0** are significantly above it.
- **24** cannot be told apart from it. They include: Hindsight `reflect` 73.0, the tuned MemBukkit lexical arm 73.0,
  `session_search` asking for 8 full sessions 71.6, Brutha docs + tool 71.6, agentsview FTS x10 70.3, ripgrep 70.3,
  the vault-memory plugin 68.9, and `session_search` at defaults 66.2.

The README and the earlier reports now point here instead of saying ±7.

## Item 6: LongMemEval-S

[LongMemEval](https://github.com/xiaowu0162/LongMemEval) is public, so it involves no client data. We used the
official cleaned LongMemEval-S file: all 500 questions, each with its own haystack of about 48 sessions. We built a
fresh store per question from that question's haystack. Retrieval runs at the session level. The reader gets
sessions in the system's rank order until 33,000 characters, shown in the official format. Recall@k uses the
official convention: the 470 non-abstention questions, "any" = at least one evidence session in the top k, "all" =
every evidence session in the top k.

Deviations from the official setup:

- The reader is **Haiku**, not GPT-4o.
- The QA judge is **`gpt-6.1-sol`** running the official `evaluate_qa.py` prompts, not `gpt-4o`. We used
  subscriptions only, no paid API.
- Session ids in the reader's context were replaced with neutral ones (`s000`…). The official ids contain the word
  "answer", which would leak the answer to the reader.

| System | recall-any@1 | recall-any@5 | recall-all@5 | recall-all@10 | **QA accuracy** |
|---|---:|---:|---:|---:|---:|
| **Vault approach** (one note per session, BM25 via the vault plugin's index) | **87.4** | **97.0** | **85.7** | **91.7** | **79.0** |
| Hermes `session_search` (sessions written through Hermes' own persistence API) | 86.2 | 94.9 | 80.4 | 86.6 | 78.2 |
| Plain .md + ripgrep (round-3 ranking) | 79.4 | 94.3 | 78.7 | 88.7 | 73.2 |
| agentsview 0.50 (FTS, vectors off) | 76.8 | 92.3 | 78.3 | 88.7 | 71.2 |

QA accuracy by question type:

| Type (n) | Vault | `session_search` | ripgrep | agentsview |
|---|---:|---:|---:|---:|
| single-session-user (64) | 98.4 | 98.4 | 90.6 | 90.6 |
| single-session-assistant (56) | 100.0 | 98.2 | 94.6 | 96.4 |
| single-session-preference (30) | **83.3** | 63.3 | 53.3 | 36.7 |
| knowledge-update (72) | **94.4** | 84.7 | 93.1 | 87.5 |
| temporal-reasoning (127) | 73.2 | **76.4** | 66.1 | 64.6 |
| multi-session (121) | 53.7 | **57.9** | 52.1 | 51.2 |
| abstention (30) | 83.3 | 86.6 | 83.3 | 86.7 |

On a public benchmark with someone else's questions, the vault approach is as good as or better than the other
cheap options. Multi-session questions (counting or combining facts across sessions) are weak for all four, which is
where top-k retrieval runs out. The sibling round 6d runs a fixed 51-question random subset (seed 7). On those 51
questions these four systems score 84.3–86.3.

**Systems not run on LongMemEval, and why.** Hindsight, Holographic, Uteke and MemBukkit each need LLM calls to save
memories. They would have to ingest about 24,000 haystack sessions, 500 questions × ~48, which is one or more Haiku
calls per session, before a single question is asked. That is too heavy for a subscription rate limit, and a
consolidating store like Hindsight needs far more than one call per session. Brutha was added later, in
round 6c, for items 1 and 3 only ([ROUND6C.md](ROUND6C.md) says why it was not run here). We posted the call estimate before running (four LLM-free systems, about 2,000 Haiku reader calls). The run
matched it: 2,000 reader calls and 2,000 GPT judge calls.

## Item 7: longer real history

We checked everything read-only:

- **Hermes `state.db`:** 14,446 sessions and 593,314 messages, from **2026-10-31** (the install) to 2026-12-08.
- **Weekly backups:** start 2026-11-15.
- **Vault `Sessions/`:** starts 2026-11-02.
- **ByteRover:** context tree and archive start 2026-11-01/02.

Real Hermes history is therefore **38 days**, and the bake-off corpus already covers Nov 2 – Dec 7. A 3–6 month
corpus does not exist, so **the longer-history rerun could not be done**. Claude Code logs go back to September,
but they are a different tool's history, not Hermes memory, so we did not use them. We will try again once there are
several months of history.

## Item 8: digest arm for changed facts

The vault's weak spot is changed facts: an older note can outrank the newer one. The live setup now writes a nightly
"Daily" digest note (Done / Decided / Still open / Tomorrow). We generated one such note per corpus day (32 notes)
with Haiku. We used the live cron's format and material script, and the writer never saw the questions. We then
re-ran the 7 changed-fact questions three times per arm, at 1× and at the ~54× scale vault from round 4.

| Arm | Haiku judge, 3 reps | Mean | GPT judge mean |
|---|---|---:|---:|
| 1× vault (control) | 85.7 / 85.7 / 85.7 | **85.7** | 100.0 |
| 1× vault + Daily digests | 71.4 / 85.7 / 85.7 | 80.9 | 95.2 |
| ~54× vault (control) | 78.6 / 64.3 / 71.4 | **71.4** | 85.7 |
| ~54× vault + Daily digests | 64.3 / 57.1 / 71.4 | 64.3 | 85.7 |

**The digests did not help.** BM25 seldom ranked a digest note high. One appeared in the reader's context in 6 of 21
answers at 1× and 3 of 21 at 54×, and was never the top note at 54×. With 7 questions, one question is 14 points,
and the second judge sees no difference at 54×. A digest only helps if retrieval surfaces it. Something like a
"prefer newest Daily note" boost, or reading the latest digest on every turn, would be the next thing to test.

## Item 9: live Honcho new-chat delay (read-only)

Round 3 found Honcho's first-turn auto-recall waited 2 s while lookups took ~6 s, so a new chat got nothing. We
measured the live default profile read-only on 2026-12-08, with load average about 10. We made no config changes.
The live settings are: `firstTurnBaseWait` 2.0 s, dialectic **off**, recall mode `context`, 2,000 context tokens.

- **First-turn recall** (the four reads Hermes makes on turn 1, 20 runs): p50 **0.30 s**, p90 0.67 s, max **0.99 s**.
  0 of 20 went over the 2.0 s budget, with 0 errors.
- **New-chat session init** (88 since the live switch, from the agent log): p50 0.09 s, max 0.53 s.
- The worst case of init plus reads is about 1.5 s, under the budget.

Round 3's problem came from the LLM-backed dialectic path, which the live config now turns off.

**Recommendation for the Dec 14 review: change nothing.** Keep `firstTurnBaseWait` at 2.0 s, which leaves about
0.5–1 s of headroom. Re-measure before turning dialectic back on, since that path caused round 3's delay. If heavy
load ever eats the headroom (load was above 30 on Dec 6), raise `firstTurnBaseWait` to 3 s rather than switching
recall to synchronous.

## Cost

- **Haiku (Claude subscription, dedicated local proxy):** 6,198 calls, 47.5 M input and 3.3 M output tokens:
  - Reader: 1,875 calls.
  - Judge: 1,876.
  - LongMemEval reader: 2,000.
  - MemBukkit distiller: 321.
  - Hindsight recall/reflect: 94. 4 of these returned an error, were retried, and all succeeded.
  - Digest writer: 32.
  
  For all of this round's logged Haiku calls, the Claude CLI's own cost report gives **$9.84** at Haiku 5.5 API list prices. (The first version said about $64, priced as Haiku 4.5, the wrong model.)
- **GPT second judge (ChatGPT plan):** 3,390 bake-off regrades (1.17 M input / 0.19 M output tokens) plus 2,000
  LongMemEval judge calls.
- **Actual spend: $0.**

## Reproducing

The new scripts are in [`bakeoff/round6/`](../bakeoff/round6/). The per-arm statistics, judge agreement, LongMemEval
metrics, digest and Honcho numbers are in [`round6_scorecard.json`](round6_scorecard.json). Labels from both judges
for every round-6 answer are in [`round6_grades_by_question.json`](round6_grades_by_question.json).

## Appendix: item 2 table


| Round | System | Score | 95% CI | Exact identifiers (13) | Decisions / rules (9) | People / approvals (8) | Changed facts (7) | Trick (5) | Δ vs same-round vault | p (paired) |
|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| r3 | vault | 78.4 | 70.3–86.5 | 73.1 | 88.9 | 68.8 | 85.7 | 5/5 | – | – |
| r3 | hindsight-native | 73.0 | 63.5–82.4 | 76.9 | 77.8 | 62.5 | 71.4 | 5/5 | -5.4 | 0.408 |
| r3 | session_search_limit8_full | 71.6 | 59.5–82.4 | 80.8 | 61.1 | 62.5 | 78.6 | 5/5 | -6.8 | 0.255 |
| r3 | vault_memory_plugin | 68.9 | 58.1–79.7 | 65.4 | 83.3 | 68.8 | 57.1 | 5/5 | -9.5 | 0.113 |
| r3 | grep | 67.6 | 56.8–78.4 | 73.1 | 66.7 | 56.2 | 71.4 | 5/5 | -10.8 | 0.053 |
| r3 | session_search_default | 66.2 | 54.1–77.0 | 76.9 | 55.6 | 56.2 | 71.4 | 5/5 | -12.2 | 0.068 |
| r3 | hindsight+tool | 58.1 | 45.9–70.3 | 50.0 | 61.1 | 50.0 | 78.6 | 5/5 | -20.3 | <0.001 |
| r3 | memanto-native | 58.1 | 44.6–71.6 | 50.0 | 61.1 | 50.0 | 78.6 | 5/5 | -20.3 | 0.004 |
| r3 | hindsight_recall_sync | 55.4 | 44.6–66.2 | 50.0 | 66.7 | 37.5 | 71.4 | 5/5 | -23.0 | <0.001 |
| r3 | mnemoteca_agent | 52.7 | 40.5–64.9 | 38.5 | 77.8 | 50.0 | 50.0 | 5/5 | -25.7 | <0.001 |
| r3 | openviking+tool | 52.7 | 39.2–64.9 | 53.8 | 38.9 | 43.8 | 78.6 | 5/5 | -25.7 | <0.001 |
| r3 | mnemosyne_tuned+tool | 51.4 | 39.2–63.5 | 50.0 | 55.6 | 50.0 | 50.0 | 5/5 | -27.0 | <0.001 |
| r3 | honcho+tool | 47.3 | 35.1–58.1 | 46.2 | 50.0 | 43.8 | 50.0 | 5/5 | -31.1 | <0.001 |
| r3 | memanto | 45.9 | 32.4–59.5 | 34.6 | 55.6 | 50.0 | 50.0 | 5/5 | -32.4 | <0.001 |
| r3 | memanto+tool | 45.9 | 33.8–58.1 | 38.5 | 55.6 | 43.8 | 50.0 | 5/5 | -32.4 | <0.001 |
| r3 | mem0+tool | 39.2 | 27.0–51.4 | 42.3 | 16.7 | 50.0 | 50.0 | 5/5 | -39.2 | <0.001 |
| r3 | mem0 | 36.5 | 25.7–47.3 | 42.3 | 16.7 | 50.0 | 35.7 | 5/5 | -41.9 | <0.001 |
| r3 | mnemosyne_tuned | 36.5 | 23.0–50.0 | 30.8 | 50.0 | 37.5 | 28.6 | 5/5 | -41.9 | <0.001 |
| r3 | session_search_real_install | 27.0 | 16.2–39.2 | 11.5 | 33.3 | 43.8 | 28.6 | 5/5 | -51.4 | <0.001 |
| r3 | honcho-native | 25.7 | 14.9–37.8 | 30.8 | 27.8 | 18.8 | 21.4 | 5/5 | -52.7 | <0.001 |
| r3 | openviking | 25.7 | 13.5–37.8 | 11.5 | 5.6 | 43.8 | 57.1 | 5/5 | -52.7 | <0.001 |
| r3 | byterover+tool | 18.9 | 8.1–31.1 | 34.6 | 16.7 | 12.5 | 0.0 | 5/5 | -59.5 | <0.001 |
| r3 | limbic+tool | 17.6 | 6.8–29.7 | 15.4 | 33.3 | 6.2 | 14.3 | 5/5 | -60.8 | <0.001 |
| r3 | limbic | 14.9 | 5.4–25.7 | 11.5 | 27.8 | 6.2 | 14.3 | 5/5 | -63.5 | <0.001 |
| r3 | hindsight | 10.8 | 2.7–20.3 | 7.7 | 16.7 | 18.8 | 0.0 | 5/5 | -67.6 | <0.001 |
| r3 | byterover | 6.8 | 1.4–14.9 | 11.5 | 11.1 | 0.0 | 0.0 | 5/5 | -71.6 | <0.001 |
| r3 | honcho | 0.0 | 0.0–0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 5/5 | -78.4 | <0.001 |
| r3 | mnemosyne_default | 0.0 | 0.0–0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 5/5 | -78.4 | <0.001 |
| r3 | mnemosyne_default+tool | 0.0 | 0.0–0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 5/5 | -78.4 | <0.001 |
| r3 | nomem | 0.0 | 0.0–0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 5/5 | -78.4 | <0.001 |
| r4 | vault | 73.0 | 63.5–82.4 | 61.5 | 88.9 | 56.2 | 92.9 | 5/5 | – | – |
| r4 | vault_full | 73.0 | 63.5–82.4 | 84.6 | 72.2 | 62.5 | 64.3 | 5/5 | 0.0 | 1.000 |
| r4 | agentsview_fts_x10 | 70.3 | 59.5–81.1 | 69.2 | 77.8 | 50.0 | 85.7 | 5/5 | -2.7 | 0.709 |
| r4 | graphify+vault | 70.3 | 60.8–79.7 | 65.4 | 94.4 | 50.0 | 71.4 | 5/5 | -2.7 | 0.640 |
| r4 | grep | 70.3 | 58.1–81.1 | 73.1 | 66.7 | 56.2 | 85.7 | 5/5 | -2.7 | 0.756 |
| r4 | grep_full | 68.9 | 56.8–79.7 | 80.8 | 66.7 | 56.2 | 64.3 | 5/5 | -4.1 | 0.554 |
| r4 | agentsview_fts | 66.2 | 55.4–77.0 | 69.2 | 77.8 | 37.5 | 78.6 | 5/5 | -6.8 | 0.265 |
| r4 | agentsview_hybrid | 66.2 | 55.4–77.0 | 69.2 | 88.9 | 43.8 | 57.1 | 5/5 | -6.8 | 0.361 |
| r4 | vault_x10 | 66.2 | 55.4–77.0 | 65.4 | 66.7 | 56.2 | 78.6 | 5/5 | -6.8 | 0.307 |
| r4 | agentsview_fts_full | 64.9 | 52.7–75.7 | 65.4 | 77.8 | 43.8 | 71.4 | 5/5 | -8.1 | 0.148 |
| r4 | grep_x10 | 62.2 | 51.4–73.0 | 65.4 | 61.1 | 50.0 | 71.4 | 5/5 | -10.8 | 0.056 |
| r4 | agentmemory_recall+tool | 52.7 | 40.5–64.9 | 50.0 | 61.1 | 56.2 | 42.9 | 5/5 | -20.3 | 0.003 |
| r4 | openviking-tuned+tool | 47.3 | 35.1–59.5 | 57.7 | 38.9 | 37.5 | 50.0 | 5/5 | -25.7 | <0.001 |
| r4 | agentmemory_recall | 45.9 | 33.8–58.1 | 50.0 | 44.4 | 43.8 | 42.9 | 5/5 | -27.0 | <0.001 |
| r4 | agentmemory_search+tool | 45.9 | 33.8–58.1 | 42.3 | 50.0 | 50.0 | 42.9 | 5/5 | -27.0 | <0.001 |
| r4 | openviking-default+tool | 44.6 | 32.4–56.8 | 50.0 | 22.2 | 43.8 | 64.3 | 5/5 | -28.4 | <0.001 |
| r4 | yantrikdb026+tool | 43.2 | 31.1–55.4 | 42.3 | 55.6 | 43.8 | 28.6 | 5/5 | -29.7 | <0.001 |
| r4 | agentmemory_search | 40.5 | 28.4–52.7 | 46.2 | 38.9 | 37.5 | 35.7 | 5/5 | -32.4 | <0.001 |
| r4 | yantrikdb+tool | 40.5 | 28.4–52.7 | 38.5 | 55.6 | 37.5 | 28.6 | 5/5 | -32.4 | <0.001 |
| r4 | openviking-tuned | 37.8 | 25.7–51.4 | 30.8 | 33.3 | 37.5 | 57.1 | 5/5 | -35.1 | <0.001 |
| r4 | yantrikdb026_x10+tool | 37.8 | 25.7–50.0 | 42.3 | 44.4 | 25.0 | 35.7 | 5/5 | -35.1 | <0.001 |
| r4 | yantrikdb026_full+tool | 36.5 | 24.3–48.6 | 38.5 | 44.4 | 25.0 | 35.7 | 5/5 | -36.5 | <0.001 |
| r4 | claude-mem+search | 28.4 | 16.2–41.9 | 23.1 | 50.0 | 18.8 | 21.4 | 5/5 | -44.6 | <0.001 |
| r4 | openviking-default | 28.4 | 17.6–40.5 | 30.8 | 5.6 | 25.0 | 57.1 | 5/5 | -44.6 | <0.001 |
| r4 | claude-mem+sysblock | 25.7 | 13.5–39.2 | 23.1 | 50.0 | 12.5 | 14.3 | 5/5 | -47.3 | <0.001 |
| r4 | claude-mem | 24.3 | 13.5–36.5 | 19.2 | 50.0 | 12.5 | 14.3 | 5/5 | -48.6 | <0.001 |
| r4 | graphify | 12.2 | 5.4–18.9 | 19.2 | 0.0 | 12.5 | 14.3 | 5/5 | -60.8 | <0.001 |
| r4 | yantrikdb | 0.0 | 0.0–0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 5/5 | -73.0 | <0.001 |
| r4 | yantrikdb026 | 0.0 | 0.0–0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 5/5 | -73.0 | <0.001 |
| r4 | yantrikdb026_full | 0.0 | 0.0–0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 5/5 | -73.0 | <0.001 |
| r4 | yantrikdb026_x10 | 0.0 | 0.0–0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 5/5 | -73.0 | <0.001 |
| r4 | yantrikdb_full | 0.0 | 0.0–0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 5/5 | -73.0 | <0.001 |
| r4 | yantrikdb_full+tool | 0.0 | 0.0–0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 5/5 | -73.0 | <0.001 |
| r4 | yantrikdb_x10 | 0.0 | 0.0–0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 5/5 | -73.0 | <0.001 |
| r4 | yantrikdb_x10+tool | 0.0 | 0.0–0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 5/5 | -73.0 | <0.001 |
| r5 | vault | 78.4 | 68.9–86.5 | 76.9 | 94.4 | 50.0 | 92.9 | 5/5 | – | – |
| r5 | brutha-docs+tool+hits | 71.6 | 60.8–81.1 | 76.9 | 88.9 | 56.2 | 57.1 | 5/5 | -6.8 | 0.321 |
| r5 | brutha-turn+tool+hits | 68.9 | 58.1–78.4 | 57.7 | 72.2 | 81.2 | 71.4 | 5/5 | -9.5 | 0.197 |
| r5 | grep | 66.2 | 54.1–78.4 | 73.1 | 55.6 | 56.2 | 78.6 | 5/5 | -12.2 | 0.100 |
| r5 | holo-factstore+tool | 64.9 | 54.1–75.7 | 61.5 | 77.8 | 56.2 | 64.3 | 5/5 | -13.5 | 0.030 |
| r5 | holo-factstore-embed+tool | 64.9 | 55.4–74.3 | 65.4 | 72.2 | 68.8 | 50.0 | 5/5 | -13.5 | 0.048 |
| r5 | brutha-docs+tool | 63.5 | 51.4–74.3 | 57.7 | 72.2 | 56.2 | 71.4 | 5/5 | -14.9 | 0.015 |
| r5 | uteke-remember+tool | 59.5 | 45.9–73.0 | 26.9 | 94.4 | 56.2 | 78.6 | 5/5 | -18.9 | 0.006 |
| r5 | uteke-doc+tool+get | 54.1 | 40.5–66.2 | 57.7 | 66.7 | 43.8 | 42.9 | 5/5 | -24.3 | <0.001 |
| r5 | holo-factstore-embed | 47.3 | 35.1–59.5 | 50.0 | 44.4 | 50.0 | 42.9 | 5/5 | -31.1 | <0.001 |
| r5 | holo-factstore | 40.5 | 28.4–52.7 | 38.5 | 44.4 | 43.8 | 35.7 | 5/5 | -37.8 | <0.001 |
| r5 | uteke-capture+tool | 35.1 | 21.6–48.6 | 30.8 | 72.2 | 12.5 | 21.4 | 5/5 | -43.2 | <0.001 |
| r5 | uteke-remember+tool@x10 | 24.3 | 12.2–37.8 | 15.4 | 22.2 | 56.2 | 7.1 | 5/5 | -54.1 | <0.001 |
| r5 | uteke-remember+autorecall | 18.9 | 9.5–28.4 | 7.7 | 5.6 | 50.0 | 21.4 | 5/5 | -59.5 | <0.001 |
| r5 | uteke-capture+autorecall | 17.6 | 8.1–28.4 | 11.5 | 22.2 | 12.5 | 28.6 | 5/5 | -60.8 | <0.001 |
| r5 | uteke-doc+tool | 17.6 | 8.1–28.4 | 15.4 | 27.8 | 6.2 | 21.4 | 5/5 | -60.8 | <0.001 |
| r5 | brutha-turn+tool | 10.8 | 4.1–18.9 | 7.7 | 5.6 | 12.5 | 21.4 | 5/5 | -67.6 | <0.001 |
| r5 | holo-extract+tool | 2.7 | 0.0–8.1 | 0.0 | 11.1 | 0.0 | 0.0 | 5/5 | -75.7 | <0.001 |
| r5 | holo-mirror+tool | 2.7 | 0.0–8.1 | 0.0 | 11.1 | 0.0 | 0.0 | 5/5 | -75.7 | <0.001 |
| r5 | holo-extract | 1.4 | 0.0–4.1 | 0.0 | 5.6 | 0.0 | 0.0 | 5/5 | -77.0 | <0.001 |
| r5 | holo-mirror | 1.4 | 0.0–4.1 | 0.0 | 5.6 | 0.0 | 0.0 | 5/5 | -77.0 | <0.001 |
| r5 | holo-default | 0.0 | 0.0–0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 5/5 | -78.4 | <0.001 |
| r5 | holo-default+tool | 0.0 | 0.0–0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 5/5 | -78.4 | <0.001 |
| r5 | uteke-doc+autorecall | 0.0 | 0.0–0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 5/5 | -78.4 | <0.001 |
| r5b | membukkit-t4000+search+lexical | 73.0 | 63.5–82.4 | 73.1 | 94.4 | 50.0 | 71.4 | 5/5 | 0.0 | 1.000 |
| r5b | vault | 73.0 | 63.5–82.4 | 61.5 | 88.9 | 62.5 | 85.7 | 5/5 | – | – |
| r5b | membukkit+ask | 67.6 | 58.1–77.0 | 57.7 | 72.2 | 62.5 | 85.7 | 5/5 | -5.4 | 0.394 |
| r5b | membukkit+search+lexical | 67.6 | 59.5–75.7 | 61.5 | 83.3 | 56.2 | 71.4 | 5/5 | -5.4 | 0.306 |
| r5b | membukkit-t4000+search | 66.2 | 55.4–77.0 | 57.7 | 77.8 | 62.5 | 71.4 | 5/5 | -6.8 | 0.355 |
| r5b | membukkit-t4000+ask | 64.9 | 54.1–75.7 | 61.5 | 66.7 | 62.5 | 71.4 | 5/5 | -8.1 | 0.268 |
| r5b | membukkit+search | 62.2 | 50.0–74.3 | 53.8 | 66.7 | 56.2 | 78.6 | 5/5 | -10.8 | 0.106 |
| r5b | membukkit-t4000+ask | 47.3 | 32.4–62.2 | 53.8 | 55.6 | 43.8 | 28.6 | 5/5 | -25.7 | 0.003 |
| r5b | membukkit+ask | 41.9 | 28.4–55.4 | 42.3 | 50.0 | 37.5 | 35.7 | 5/5 | -31.1 | <0.001 |

