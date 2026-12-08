# Which memory should a Hermes agent use? A bake-off on one person's real history

December 2026. Eight setups were scored on the same 42 frozen questions about one user's last 30 days of
Hermes chats and Kanban work. Two controls were added: no memory at all, and plain Markdown files searched with
ripgrep. The corpus is private (real client work), so this repo publishes the method, the code, a
[scrubbed copy of the questions](report/questions_scrubbed.json) and
[every grade per question ID](report/grades_by_question.json). The raw answers are not published.

## Findings

1. **A folder of Markdown files plus a full-text index did as well as the best memory product.** It scored 78%
   (76% when rerun with the plugin in this repo). Honcho scored 77% and Hindsight 70–77%. The folder needed no
   LLM, no server and no money, and lookups took about 1 ms.
2. **Even plain files with ripgrep scored 70%,** level with Hindsight's recall path and ahead of Mem0 (60%). Most
   of the value comes from keeping the full sessions and searching them. The index adds ranking (about +6
   points, within noise) and makes lookups 60× faster.
3. **No memory scored 1%.** The questions really did need the history: the model could not guess the answers,
   and it never made one up.
4. **Summaries lose the details people ask about.** Half the answerable questions (19 of 37) need an exact
   identifier: a PR number, commit SHA, build number, incident ID or dollar amount. The systems that summarise
   or extract "facts" when they save did worst: ByteRover 23%, Limbic 24%, Mem0 60%. The systems that kept or
   could search the raw text did best.
5. **No system invented answers to the trick questions.** All of them refused all 5 questions that had no
   answer.

## Scorecard

Score = correct + ½ × partial over the 37 answerable questions. Abstain = trick questions correctly refused.
**Cost columns are API-equivalent.** We paid $0 extra: every LLM call ran on Claude Haiku through a Claude
subscription via the Claude Agent SDK runtime (see [Cost](#cost)). The two $/mo columns show what saving
memories would cost if you are *not* on a subscription and pay Haiku API list prices, at this user's volume
(about 4M tokens a month of chat, 28M of Kanban work). Rows at $0 need no LLM to save or recall, so they cost
nothing either way.

| System | Score | Fully right | Wrong / made-up | Abstain | Recall p50 | API-equiv. $/mo chat (no subscription) | API-equiv. $/mo chat + Kanban (no subscription) | License | Setup |
|---|---|---|---|---|---|---|---|---|---|
| **Markdown vault + SQLite FTS5/BM25** (Memex-style stand-in) | **78%** | 59% | 1 / 0 | 5/5 | 0.001 s | $0 | $0 | (stand-in) | Trivial. Nothing runs. |
| Same, rerun with this repo's plugin index | 76% | 54% | 0 / 1 ¹ | 5/5 | 0.003 s | $0 | $0 | MIT | Trivial |
| **Honcho** (local; representation + search) | **77%** | 57% | 1 / 0 | 5/5 | 5.9 s | $12 | $92 | AGPL-3.0 | Medium. 5 containers. |
| Hindsight (its own answer) | 77% | 62% | 2 / 1 | 5/5 | 37 s ² | $78 + recall | $624 + recall | MIT | Easy. Slow consolidation. |
| Hindsight (recall + reader) | 70% | 46% | 2 / 0 | 5/5 | 3.9 s | $78 | $624 | MIT | Easy |
| **Plain .md files + ripgrep** (control) | **70%** | 51% | 0 / 0 | 5/5 | 0.18 s | $0 | $0 | – | Trivial |
| Memanto | 69% | 51% | 1 / 0 | 5/5 | 0.07 s | $0 | $0 | Apache-2.0 client; server non-commercial, single node | Medium. 2 containers. |
| Mem0 | 60% | 41% | 3 / 0 | 5/5 | 0.16 s | $10 | $77 | Apache-2.0 | Easy |
| Limbic | 24% | 14% | 1 / 0 | 5/5 | 0.04 s | $0 | $0 | MIT (was PolyForm-NC until 2026-11-20) | Easy |
| ByteRover | 23% | 14% | 3 / 0 | 5/5 | 1.3 s | $75 | $596 | Elastic-2.0 | Easy, but crashed on Node 26 |
| Honcho (its own "dialectic" chat answer) | 16% | 8% | 8 / 0 | 5/5 | ~6 s | $12 | $92 | AGPL-3.0 | as above |
| **No memory** (control) | **1%** | 0% | 0 / 0 | 5/5 | – | $0 | $0 | – | – |

¹ The judge marked one answer "made-up" because it added a timestamp and a backup name that are not in the
gold answer. They may well be in the source session; the grade was left as the judge gave it.
² Hindsight's own answer (reflect) is a separate LLM call per question. Its p50 is 37 s; recall alone is 3.9 s.

By question type:

| System | Standing rules (10) | Past decisions (7) | Kanban outcomes (13) | Facts that changed (7) |
|---|---|---|---|---|
| Markdown vault + FTS (stand-in) | 85% | 57% | 85% | 79% |
| Plugin index (rerun) | 85% | 71% | 65% | 86% |
| Honcho | 85% | 64% | 81% | 71% |
| Hindsight (own answer) | 90% | 79% | 73% | 64% |
| Hindsight (recall + reader) | 75% | 64% | 69% | 71% |
| Plain .md + ripgrep | 80% | 50% | 69% | 79% |
| Memanto | 80% | 43% | 69% | 79% |
| Mem0 | 65% | 43% | 54% | 79% |
| Limbic | 50% | 14% | 12% | 21% |
| ByteRover | 25% | 7% | 23% | 36% |
| No memory | 0% | 0% | 4% | 0% |

**Footprint.**

| System | What runs | RAM | Disk for this corpus |
|---|---|---|---|
| Markdown vault + FTS | nothing (SQLite file read in-process) | ~30 MB | 2.1 MB notes + 2.8 MB index; indexing 375 notes took 0.07 s |
| Plain .md + ripgrep | nothing | – | 2 MB |
| Honcho | API, deriver, Postgres, Redis, Ollama | ~0.9 GB | ~0.2 GB DB + 0.3 GB embedder + images; 46 min to ingest |
| Hindsight | Python daemon + embedded Postgres | 0.6 GB (2.2 GB peak) | 740 MB |
| Memanto | server + Ollama | ~0.2 GB | 0.3 GB embedder + 0.8 GB image; >30 min background indexing |
| Mem0 | library + local vector store | ~1.0 GB | 48 MB |
| Limbic | plugin + local models | ~1.9 GB | 1.0 GB |
| ByteRover | Node daemon | small | 47 MB |

## How the test worked

- **Corpus.** 375 items, about 372k tokens, from one user's last 30 days: 66 chat sessions, 91 Kanban worker
  sessions (the brief plus the outcome calls) and 164 notes from the user's previous memory tool. Injected memory
  blocks, plugin context, images and compaction summaries were removed first. Every system ingested the same
  items, oldest first.
- **Questions.** 42 questions were written from the corpus and frozen (hashed) before any system ran. Each gold
  answer cites its source session. The mix: 10 standing rules, 7 past decisions, 13 Kanban outcomes, 7 facts
  that changed over time (only the newest value counts) and 5 trick questions with no answer.
- **Same reader for everyone.** Each system's recall output went to the same Claude Haiku "reader" prompt,
  which answered from that context only. Systems that have their own answer feature (Hindsight reflect, Honcho
  dialectic chat) were also graded on that answer, separately.
- **Judge.** Haiku graded each answer against the gold as correct, partial, wrong, stale, made-up or missed. Two
  random samples of 10 grades were checked by hand. Three grades went from partial to correct, because the judge
  had marked complete answers "partial" over a small missing detail. Those three are applied and listed in
  `grades_by_question.json`. A later hand check of the vault found three more of the same kind; they were
  *not* applied, so every system had the same level of checking.
- **Noise.** With 37 answerable questions, one question is 2.7 points. (Round 6 measured the 95% interval by bootstrap: about ±11 points on one score; see [report/ROUND6.md](report/ROUND6.md#item-5-real-error-bars). Paired comparisons on the same questions are tighter.)
  The vault, Honcho, Hindsight, ripgrep and Memanto are statistically tied. Mem0 is a step behind. ByteRover,
  Limbic and Honcho's chat answer are clearly behind.
- **Cost.** <a id="cost"></a>Every LLM call (ingest, recall, the reader and the judge) used Claude Haiku
  through a Claude subscription, via the **Claude Agent SDK** runtime: the headless Claude Code CLI (`claude -p`)
  behind a small local proxy, [`bakeoff/sdk_proxy.py`](bakeoff/sdk_proxy.py). The proxy listens on 127.0.0.1
  and speaks both the OpenAI chat-completions and the Anthropic Messages formats, so Honcho, Mem0, Hindsight
  and the judge could point at it like any API. It turns each request into one CLI call signed in to the
  subscription, strips any API key from the CLI's environment, and logs token counts (never text) per system.
  Our actual extra spend was **$0**. The whole test made 4,879 calls: 89.6M prompt tokens and 8.0M output
  tokens. At API list prices that would be about **$12.41**. The two controls and the plugin rerun added about
  250 more calls. All dollar figures in this report are these **API-equivalent** costs: what you would pay
  without a subscription. Prices used, as billed in the Claude CLI's own cost report (`total_cost_usd`) and
  fitted exactly from 2,800 logged calls: **$0.10/M input, $0.20/M cache write, $0.01/M cache read, $0.50/M
  output.** Check current prices before reusing them. Before routing background work like a memory system's
  ingest through your own subscription, check the subscription's terms and usage limits: ingest can make
  thousands of calls a day, and they count against the same limits as your interactive use.

## Caveats

- **The Memex stand-in.** The Obsidian "Memex" plugin we meant to test could not be installed: its pinned
  source is gone from GitHub. The 78% row is a stand-in built from its catalog description: one note per item
  with front matter, SQLite FTS5 with BM25 (title weighted 4×), and the 8 best hits read in full (the 6,000-character
  window with the most matching words). The plugin in this repo uses the same design and scored 76% on a rerun,
  so the result does not depend on that plugin.
- **Best-case saving for the vault.** In the test, every session went into the vault word for word. A vault only
  knows what gets written to it. That is why the plugin here exports every finished session automatically,
  instead of relying on the agent to decide what to save.
- **Context size.** The vault, ripgrep and Honcho each handed the reader about 33–36k characters per question;
  Mem0 handed it 10k. Some of the gap is simply more raw text.
- **Hindsight is under-scored.** Its background consolidation was only about 6% done when it was graded. The
  full consolidation cost (~$4 for this corpus) is extrapolated from 68 measured calls.
- **ByteRover crashed.** On Node 26 it hit a "FileHandle closed during garbage collection" crash that killed
  some queries (one question failed 3 of 3 tries); 2 of 375 saves also failed on empty model replies. The same
  crash appeared in the user's live install. Treat its score as "as it runs today on Node 26", not its best.
- **Honcho's two paths.** Honcho's representation + message search scored 77%, but its own "dialectic" chat
  answer scored 16% (8 wrong answers). If you use Honcho, inject the representation and search results, not the
  dialectic answer.
- **One user, 42 questions, one month.** The history is one technical user's chats and Kanban work. Questions
  were written by the same agent that ran the test, from the corpus, before any system ran. A different user
  or question mix could rank the systems differently. Rerun it on your own history (see `bakeoff/`).

## Why plain Markdown and BM25 did so well

- **The questions are about specifics.** "Which PR", "what SHA", "which build number", "what did I decide about X".
  These words appear verbatim in the session where the thing happened. Keyword search with BM25 finds exact
  tokens such as `#4417` or `PQ7XK2M`. Embeddings blur them, and LLM-extracted "facts" often drop them.
- **Nothing is lost at save time.** Raw sessions keep every identifier and the order of events. A system that
  summarises or extracts at save time has to guess what will matter later. ByteRover and Limbic guessed wrong
  most of the time.
- **The reader does the understanding.** A strong model reading 8 relevant raw excerpts can work out "the
  newest value" or "why" by itself. Memory only has to put the right text in front of it.
- **Where it is weaker.** The vault was behind Hindsight on "past decisions" (57% vs 79%). Those questions are
  phrased in words that do not appear in the source ("why was a separate org recommended"), so the keyword
  overlap is lower. A semantic layer helps there.

## The tradeoffs

### Plain local Markdown files vs an Obsidian vault

To the agent they are the same thing. An Obsidian vault is a folder of Markdown files, and this plugin only
reads and writes files. What Obsidian adds is for you:
- a reading and editing UI, with search and backlinks;
- Sync to your phone;
- a graph view of `[[links]]`.

The bake-off numbers don't change either way. Use Obsidian if you want to read, fix or curate what the agent
remembers. You can correct a wrong fact in a note and the next search uses it, which no database-backed memory
here allows. Skip Obsidian if you don't. Keep raw session exports in their own folder, and leave it out of
Sync if you don't want transcripts on your phone.

### Index or no index (vs "just grep")

Plain files with ripgrep scored 70%; the BM25 index scored 76–78%. The difference is within noise, so storing
Markdown locally really is most of the win. The index adds:
- ranking: BM25 weighs rare words and titles, so the right session tops the list more often;
- speed: 1–3 ms instead of 180 ms at 375 notes, a gap that grows with the vault;
- filters such as date and kind.

Missed answers fell from 4 to 0.

### Vault vs Honcho vs hybrid

| | Vault (this plugin) | Honcho | Hybrid |
|---|---|---|---|
| Score here | 76–78% | 77% | not separately scored |
| Recall | on demand: the agent calls `vault_search` | automatic: injected every turn | both |
| Cost | $0 | $0 on a subscription; ~$12–92/mo API-equivalent without one | as Honcho |
| Runs | nothing | 5 containers | 5 containers |
| You can read and fix it | yes | no (API only) | the vault part, yes |
| Knows about you (style, preferences) | only if written down | yes, a user model | yes |

The vault is the simplest thing that scored at the top. Honcho adds automatic, every-turn context and a model
of the user, at the price of a server stack and 6-second recall. The hybrid is what the author now runs on
trial: Honcho as the memory provider for ambient context, plus this plugin as the exact-recall layer the agent
searches for IDs and decisions. The plugin is not a memory provider, so it runs next to Honcho, Mem0 or any
other provider without conflict. The hybrid was not scored separately; its upside is that the two fail
differently.

### One nightly summary vs saving full sessions

Common advice says to save a short summary of each day or session, not the transcript. On this question set
that advice is costly. 19 of the 37 answerable questions need an exact identifier, and the systems that
condense at save time scored 23–60%. The systems that kept the raw text scored 70–78%. Summaries are good for
reading and for "what happened this week", so do both:
- save every session verbatim (the plugin's exporter, in a folder you don't need to read);
- write a nightly digest that links to those sessions (`templates/cron/nightly-digest.md`), for you and for
  quick orientation.

The search finds the IDs in the raw notes, and the digest tells you where to look.

## Reproducing

`bakeoff/` contains the harness that produced these numbers, with private paths replaced by settings. Run
`python -m bakeoff.build_corpus --sample` for a dry run on a tiny synthetic corpus. Point it at your own
`state.db` to build a private corpus from your history. See [bakeoff/README.md](bakeoff/README.md).
