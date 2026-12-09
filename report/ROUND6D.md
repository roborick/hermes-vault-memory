# Round 6d: Hindsight on local models, on a cloud GPU

> **Model label corrected 2026-12-09.** This report first named the reader and judge `claude-haiku-4-5`. That is the model id the local proxy advertises. The proxy forwards every call to the Claude CLI's `haiku` alias, and the CLI's own cost report for every logged call matches Claude Haiku 5.5 list prices, not Haiku 4.5. The model that answered was Haiku 5.5. Scores are unchanged.

> Published on 2026-12-09 as ROUND7.md and renamed to round 6d the same day. The GPU run was planned as part of round 6, and "Round 7" is the separate test of applying memory (corrections, superseded instructions, contradictions, forgetting) promised in the Reddit thread.

Round 4 couldn't run Hindsight on local models. On a 24 GB Mac, the documented models needed an estimated 3 to 11
days to process the corpus. This round rents one GPU and tries again:

- **Hardware.** One AWS `g6e.xlarge` (NVIDIA L40S, 48 GB) in the repo owner's own AWS account, us-east-1.
- **Models.** The two models round 4 found working with Hindsight, both served by llama.cpp:
  - Gemma 3 12B, which is Hindsight's Ollama default.
  - Gemma 4 E2B, which is its llama.cpp default.
- **Where the corpus went.** The private corpus was sent to that instance over SSH, to the owner's own cloud account
  and not to a SaaS, with the owner's explicit approval. The instance and everything attached to it was deleted
  afterwards (see [Teardown](#teardown-and-cost)).

Nothing else changed from [round 3](ROUND3.md):

- **Corpus and questions.** Same corpus, same 42 frozen questions (37 answerable, 5 trick).
- **Harness.** Same per-turn replay through the real plugin hooks.
- **Grading.** Same Haiku reader and Haiku judge, on the Mac through the Claude subscription. No Claude credentials
  were put on the instance.
- **Score.** Score = (fully right + ½ × partly right) / 37. The 95% interval on one score is about ±11 points
  ([round 6](ROUND6.md#item-5-real-error-bars)).
- **Local models did all of Hindsight's own LLM work.** That covers retain (fact extraction), consolidation and
  `reflect`.

The vault control re-run in this round scored **73.0**, the same as rounds 3, 4 and 5b, so the harness still
reproduces.

## Short version

- **Consolidation could not finish on local models within budget, so no arm here is the clean "fully consolidated"
  comparison round 3 got.**
  - **Gemma 4 E2B.** Ingest took 5.5 h of wall time, but when the questions began, 2,786 facts were still waiting
    for consolidation. A drain cleared about 3.5 facts a minute, roughly 13 more hours.
  - **Gemma 3 12B.** Ingest took 10.2 h. It ended with 7,030 facts pending and 67 failed consolidations.
  - **The skill rule.** The bake-off rule is to grade only after the queue drains, so every row below is labelled as
    graded at partial consolidation.
- **Hindsight's own answer (`reflect`) on local models: 45.9% (Gemma 4 E2B) and 41.9% (Gemma 3 12B).** Round 3's
  Haiku-backed Hindsight scored 73.0. The local runs also refused fewer trick questions (2/5 and 3/5, against 5/5)
  and made up 3 and 2 answers, against 0.
- **The plugin's default recall is near zero (10.8% and 4.1%), the same as round 3's 10.8%.** The plugin only
  recalls consolidated observations by default (`recall_types` unset means observation-only). Round 3's
  `+tool` arm reached 58.1 because its store was fully consolidated. Here, with most facts never consolidated, the
  same arm scored 13.5 and 6.8.
- **With `recall_types=observation,world,experience`, local-model Hindsight is in range of the vault.** This
  setting makes recall also return the raw facts that retain extracted, which don't wait for consolidation. With the
  recall tool, Gemma 3 12B scored **64.9** (Gemma 4 E2B: 50.0).
  - That is above round 3's Haiku-backed `+tool` arm (58.1, defaults) and inside the vault's error bars (73.0 ±11).
  - It is a non-default setting, labelled separately below.
- **LongMemEval-S, 10-question fixed subset, Gemma 4 E2B: recall → reader 6/10, `reflect` 8/10, vault 9/10.** This
  is too small to separate the systems; see [LongMemEval-S](#longmemeval-s). Round 6 already ran the vault on all
  500 questions (79.0%).
- **Cost: about US$23 of GPU time (estimated; see [cost](#teardown-and-cost)).** All Haiku calls ran on the
  subscription, so the actual spend on them was $0.

## Results: the 42 frozen questions

Percent of the 37 answerable questions. Round-3 rows are copied from [round3_scorecard.json](round3_scorecard.json);
round-6d rows come from [round6d_scorecard.json](round6d_scorecard.json), with per-question labels in
[round6d_grades_by_question.json](round6d_grades_by_question.json).

- **"auto"** is what the plugin injects on its own before the model answers (auto-recall).
- **"+tool"** adds the plugin's `hindsight_recall` tool, called once with the question.
- **"all types"** sets `recall_types: observation,world,experience` in the plugin config. This is the only setting
  changed, and it is not the default.
- **Wrong** counts wrong and stale answers. **Made up** counts confident answers with no basis. **Trick** is the 5
  questions whose answer is not in the corpus.
- **Recall p50** is the time to fetch memory. For the own-answer rows it is the whole `reflect` call on the local model.
- **Reader input** is the median characters handed to the shared reader.

| System | Round | LLM inside Hindsight | Score | Fully right | Wrong | Made up | Missed | Trick | Recall p50 | Reader input |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Vault-memory export + BM25 (control, re-run) | 7 | none | 73.0 | 48.6 | 0 | 1 | 0 | 5/5 | 2 ms | 33,271 |
| Hindsight `reflect` (own answer), fully consolidated | 3 | Haiku 5.5 | 73.0 | 51.4 | 2 | 0 | 0 | 5/5 | 43.4 s | — |
| **Hindsight all types + tool** | 7 | Gemma 3 12B | **64.9** | 37.8 | 1 | 1 | 2 | 4/5 | 1.3 s | 37,338 |
| Hindsight auto + tool (defaults), fully consolidated | 3 | Haiku 5.5 | 58.1 | 37.8 | 3 | 0 | 4 | 5/5 | 6.5 s | — |
| **Hindsight all types, auto** | 7 | Gemma 3 12B | **58.1** | 29.7 | 3 | 1 | 2 | 4/5 | 0.7 s | 18,596 |
| **Hindsight all types + tool** | 7 | Gemma 4 E2B | **50.0** | 16.2 | 4 | 0 | 2 | 5/5 | 1.4 s | 37,317 |
| **Hindsight `reflect` (own answer)** | 7 | Gemma 4 E2B | **45.9** | 24.3 | 9 | 3 | 3 | 2/5 | 75.3 s | — |
| **Hindsight all types, auto** | 7 | Gemma 4 E2B | **41.9** | 8.1 | 5 | 0 | 4 | 5/5 | 0.7 s | 18,622 |
| **Hindsight `reflect` (own answer)** | 7 | Gemma 3 12B | **41.9** | 13.5 | 11 | 2 | 0 | 3/5 | 33.6 s | — |
| **Hindsight auto + tool (defaults)** | 7 | Gemma 4 E2B | **13.5** | 5.4 | 5 | 0 | 24 | 5/5 | 1.0 s | 46,973 |
| Hindsight auto (defaults) | 3 | Haiku 5.5 | 10.8 | 5.4 | 0 | 0 | 31 | 5/5 | 3.1 s | — |
| **Hindsight auto (defaults)** | 7 | Gemma 4 E2B | **10.8** | 5.4 | 5 | 0 | 26 | 5/5 | 0.5 s | 23,339 |
| **Hindsight auto + tool (defaults)** | 7 | Gemma 3 12B | **6.8** | 0.0 | 3 | 1 | 29 | 4/5 | 0.9 s | 43,445 |
| **Hindsight auto (defaults)** | 7 | Gemma 3 12B | **4.1** | 0.0 | 3 | 1 | 31 | 4/5 | 0.5 s | 21,549 |

Round-3 recall latencies were measured on the Mac with Hindsight's embedded daemon. Round-7 latencies go over an SSH
tunnel to the GPU instance, so they are not comparable.

**Why the defaults score near zero.** The plugin's code says so directly: with `recall_types` unset it recalls only
`observation` facts, "Hindsight's consolidated, deduplicated layer". Observations come only from consolidation.

- **Gemma 4 E2B.** At the start of the ask the bank held 1,010 observations against 2,786 facts still waiting.
- **Gemma 3 12B.** The bank held 822 observations against 7,030 waiting.

The default recall was searching a small, early slice of the history. The "missed" column shows this: 24 to 31
questions got nothing useful. The reader context was not empty, because Hindsight still returned its
nearest observations, but they were from the wrong period. The "all types" rows search the same banks with the
world and experience facts included, and "missed" drops to 2 to 4.

**Why `reflect` is lower than round 3.** `reflect` runs its own agent loop on the local model.

- **Context overflows.** 17 of 42 Gemma 4 E2B `reflect` calls first failed because the request (about 33k tokens)
  overflowed llama.cpp's 32k-per-slot context. All 17 were re-run once with 64k slots, all 17 then succeeded, and
  the re-run answers are the graded ones.
- **One timeout.** One Gemma 3 12B call (a decision question) needed 79,232 tokens. It was retried once with a
  single 128k slot, Gemma 3's maximum, and still hit Hindsight's 300-second `reflect` timeout. It is graded as given
  (an error message, judged wrong).
- **Model quality.** Apart from those, the local models' answers were simply weaker. They had more wrong answers
  (9 and 11, against 2), refused fewer trick questions, and made up answers round 3 never did.

**By question type** (from the scorecard; "changed" is the 7 questions whose fact changed during the month):

| Arm | Policy | Decision | Kanban | Changed |
|---|---:|---:|---:|---:|
| Vault control | 95.0 | 64.3 | 65.4 | 64.3 |
| Gemma 3 12B all types + tool | 70.0 | 50.0 | 73.1 | 57.1 |
| Gemma 3 12B all types, auto | 60.0 | 35.7 | 61.5 | 71.4 |
| Gemma 4 E2B all types + tool | 65.0 | 35.7 | 46.2 | 50.0 |
| Gemma 4 E2B `reflect` | 70.0 | 28.6 | 46.2 | 28.6 |
| Gemma 3 12B `reflect` | 40.0 | 28.6 | 46.2 | 50.0 |

## Ingest and consolidation

Both banks were filled in parallel on the same GPU, each by its own `hindsight-api` 1.3.1 process (`local_external`
mode, on the instance). Each had its own llama.cpp server and the same replay as round 3: 321 items, oldest first,
through the plugin's per-turn hooks.

| | Gemma 4 E2B | Gemma 3 12B |
|---|---:|---:|
| Documents | 321 / 321 | 321 / 321 |
| Nodes (facts + observations) | 4,816 | 8,857 |
| Links | 181,508 | 475,877 |
| Observations at start of ask | 1,010 | 822 |
| Facts waiting for consolidation at start of ask | 2,786 | 7,030 |
| Failed consolidations | 0 | 67 |
| Ingest wall time, first start to last item | 5.5 h | 10.2 h |
| Generation speed, single stream (llama.cpp) | about 213 tok/s | about 78 tok/s |

- **Consolidation runs one operation at a time per bank in Hindsight 1.3.1.** GPU speed is not what limits it. With
  ingest finished, the Gemma 4 E2B bank cleared about 85 facts in 24 minutes, which projects to about 13 more hours.
  Gemma 3 12B, at well under half the token speed and 2.5 times the backlog, was further away still. Neither fit the
  US$40 budget, so both were asked as they stood. Consolidation kept running during the asks: by the end of the
  Gemma 4 E2B asks the bank had 1,202 observations and 2,556 facts waiting. The five Gemma 4 E2B arms therefore saw
  slightly different banks; the defaults arms ran first.
- **The 67 Gemma 3 12B failures were batch consolidation calls.** Hindsight logged them as failed LLM batch calls; its
  log shows replies discarded for leaving out text they had to include, then asked again.
- **Context size mattered.**
  - **12k per slot (aborted).** The first attempt used 12k tokens per slot. About 230 consolidation calls and every
    `reflect` failed with "exceeds the available context size". That run was
    discarded and restarted from zero at 32k per slot. It is not in any number here.
  - **64k and 128k for `reflect`.** `reflect` needed 64k slots (Gemma 4 E2B) and, for one question, more than
    128k (Gemma 3 12B).
- **Interruptions.**
  - **Out of memory.** The Gemma 3 12B llama.cpp server was killed once by the host running out of RAM. The fixes
    were llama.cpp's `--cache-ram` limit and a 16 GB swap file. The failed retains were retried.
  - **External SIGTERM.** Both Mac-side replay processes were stopped once by a SIGTERM from outside this round.
    Both resumed from the replay's own saved state, without re-sending items.
  - **Deliberate pause.** Gemma 3 12B was paused for about 1.5 h to free the GPU for the LongMemEval ingest.

## LongMemEval-S

[Round 6](ROUND6.md#item-6-longmemeval-s) already ran the vault approach on all 500 LongMemEval-S questions (79.0%,
GPT judge). Hindsight on a local model is far too slow for that.

- **Per-question cost.** Each question has its own haystack of about 48 sessions. One haystack took about 50 minutes
  to retain on Gemma 3 12B, with consolidation still running.
- **What was run instead.** A **fixed 10-question subset**, one question from each of the 10 type strata (6 types,
  4 of them with an abstention variant). It was built by a seeded script ([lme.py](../bakeoff/round6d/lme.py)
  `subset`; the subset file's sha256 is `368f4691…`). The model was Gemma 4 E2B only.
- **What was held fixed.** The official `longmemeval_s_cleaned.json` data, the official reader prompt and the
  official `get_anscheck_prompt` judge prompts.
- **Judge change.** The judge model is Haiku instead of the official gpt-4o.
- **Consolidation.** The 10 banks were asked at partial consolidation, with 655 to 902 facts each still waiting.

| Arm (same 10 questions) | Correct |
|---|---:|
| Hindsight (Gemma 4 E2B) recall → Haiku reader | 6 / 10 |
| Hindsight (Gemma 4 E2B) `reflect` (own answer) | 8 / 10 |
| Vault BM25 → Haiku reader (this round) | 9 / 10 |
| Vault (round 6, GPT judge) | 9 / 10 |

- **Recall arm misses.** The recall arm missed the single-session-assistant, single-session-preference,
  single-session-user and temporal-reasoning questions.
- **`reflect` misses.** `reflect` missed both temporal-reasoning questions, one of them an abstention question.
- **The vault's one miss** was a temporal-reasoning question.
- **Too small to rank.** Ten questions cannot separate these arms: a one-question gap is noise.
- **Larger vault run.** On a larger fixed subset of 51 questions, the vault scored 78.4% with the Haiku judge, close
  to round 6's 79.0% on all 500. Round 6's GPT-judged vault got 43 of the same 51 right (84.3%).

## Setup

- **Instance.** `g6e.xlarge` (4 vCPU, 32 GB RAM, one L40S 48 GB) in us-east-1d.
  - **OS and disk.** AWS Deep Learning Base OSS Nvidia Driver GPU AMI (Ubuntu 24.04, 20261204) and a 200 GB gp3 root volume, encrypted.
  - **Network.** Its own security group with no inbound rule except SSH from the operator's current IP. When the
    Mac's IP changed, a small keeper script moved that single rule.
  - **Tagging.** Every resource was tagged `Project=memory-bakeoff`.
- **Dead-man switch.** `shutdown -h +1440` on the instance, plus instance-initiated shutdown set to *terminate*.
- **Software** (checksums in [setup.sh](../bakeoff/round6d/setup.sh)):
  - llama.cpp b13069 (CUDA 12.8 build).
  - `gemma-3-12b-it-Q4_K_M.gguf` from ggml-org and `google_gemma-4-E2B-it-Q4_K_M.gguf` from bartowski, both
    pinned by commit and sha256.
  - `hindsight-api` 1.3.1, the same version as rounds 3 and 4, using Hindsight's `openai_compatible` provider
    pointed at the local llama.cpp server.
  - Hindsight's own embedding and reranker models ran on the instance as well.
- **Mac side.**
  - **Plugin.** The same Hermes Hindsight plugin as round 3 in `local_external` mode, pointed at the instance
    through an SSH tunnel.
  - **Replay, reader and judge.** The replay harness, the shared reader and the judge stayed on the Mac. The reader
    and judge used a dedicated local proxy to subscription Haiku.
  - **What went back to the Mac.** Hindsight's retrieved context and `reflect` answers. No Claude credentials ever
    went to the instance.
- **Scripts.** Everything that produced these numbers is in [bakeoff/round6d/](../bakeoff/round6d/), published as run.

**Disclosures:**

- **Partial consolidation (see above).** Every Hindsight row was graded at partial consolidation. This breaks the
  bake-off's own rule, so the rows are labelled.
- **`recall_types` is not the default.** The "all types" arms change one plugin setting. They are reported as their
  own rows, and the defaults rows are kept.
- **Reflect re-runs.** 17 Gemma 4 E2B `reflect` calls were re-run once after the context was raised (32k → 64k).
  One Gemma 3 12B call still timed out at 128k and is graded as the error it returned.
- **No hand overrides this round.** Round 3 applied one hand override, to question K02 (partial).
- **No second judge this round.** [Round 6](ROUND6.md#item-4-second-judge) measured Haiku-vs-GPT agreement at 77%.
- **The 12k-context first attempt was discarded.** It is described above and not used.

## Teardown and cost

Teardown was done and checked with `describe-*` calls in the account and region:

- **Instance.** Terminated.
- **Root volume.** Deleted on termination; `InvalidVolume.NotFound`.
- **Snapshots.** None were ever made; 0 snapshots owned by the account.
- **Security group and key pair.** Deleted.
- **Tagged resources.** No instance, volume, snapshot, security group, key pair or network interface tagged
  `Project=memory-bakeoff` remains.
- **Resource Groups Tagging API.** It still listed the deleted instance, volume, network interface and
  security-group rule a few minutes after deletion. Its index lags. Each of those was checked directly and returned
  NotFound or terminated.
- **One unrelated Elastic IP.** One untagged Elastic IP already in the account was left alone. This round did not
  create it.

**Cost (estimate; AWS Cost Explorer had not posted the day yet):**

| Item | Amount |
|---|---:|
| `g6e.xlarge` on-demand, 12.32 h at $1.861/h | $22.93 |
| 200 GB gp3 for 12.32 h | $0.27 |
| **Total** | **≈ $23.20** |

- **Haiku calls.** The Mac-side proxy made 982 Haiku calls: reader, judge and LongMemEval. All went through the
  Claude subscription, so the actual spend was $0. API-equivalent: about $1.42 at Haiku 5.5 list prices ($0.10 per
  million input tokens, $0.50 per million output, cache writes and reads at the list multipliers), as reported by the
  Claude CLI.
- **Hindsight's own LLM calls** (retain, consolidation, `reflect`) all ran on the GPU instance. That is the GPU cost
  above.

## What this means for a Hindsight user

- **Running Hindsight on local models is possible on one rented GPU, but slow.** Consolidation is the bottleneck,
  and in 1.3.1 it runs one operation at a time per bank. A month of one user's agent history left thousands of facts
  unconsolidated after 5 to 10 hours.
- **On a backlog, the plugin defaults are a trap.** Observation-only recall finds almost nothing until consolidation
  catches up. Setting `recall_types` to include `world,experience` made the same banks useful right away: 64.9 with
  Gemma 3 12B, inside the vault's error bars.
- **`reflect` on small local models is not a drop-in replacement for `reflect` on Haiku.** It scored 42–46 against
  73, with more made-up answers. It needed far more context than the default llama.cpp settings give, and long
  questions can hit its 300-second timeout.
