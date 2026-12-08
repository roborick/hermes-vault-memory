# Long-term shadow test (aggregate numbers)

Started 2026-12-08, after round 6. Five memory systems from rounds 3-6 run as sandboxed, store-only copies on
the same machine as Hermes. Each night they ingest that day's new Hermes sessions. None of them answers live
traffic.

| system | what is stored and how it is asked |
|---|---|
| vault | vault-memory BM25 index over one note per session; top 8 notes, 6,000 characters each |
| holo+tool | Holographic `fact_store`; each turn is added as facts, asked with `fact_store search` |
| honcho+tool | self-hosted Honcho with its deriver; asked with `honcho_search` |
| hindsight-native | Hindsight (local embedded); asked with `hindsight_reflect` |
| brutha+tool | Brutha Solo 1.0.2, one `memory_save` per turn; asked with `memory_search`, hits only |

Every week, 10 questions are drafted from that week's real sessions. Each draft has to quote its evidence
verbatim. The set is frozen before any system is asked: its sha256 is committed to a private repository. The set
is asked at 0 weeks, then again at 1, 4 and 12 weeks after freezing. The same Haiku reader and judge are used as
in rounds 3-6. Score = correct + half of partial, as a percentage of the 10 questions.

The questions, answers and sessions stay private because they contain client data. This folder holds only
numbers:

- `aggregate.csv` lists score, correct, partial and recall latency (p50 and max, in seconds) for each set, age and
  system.
- `sizes.csv` gives the on-disk store size in bytes for each system over time, with the number of sessions fed.
- `frozen_sets.csv` gives the sha256 of each private question file and its freeze time.

One 10-question set has a 95% interval of about ±25-30 points. Read trends across sets and ages, not single cells.
