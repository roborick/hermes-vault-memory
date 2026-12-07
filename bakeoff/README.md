# Bake-off harness

This is the code that produced the numbers in [../REPORT.md](../REPORT.md). Use it to rerun the comparison on your
own Hermes history.

> **Privacy.** A corpus built from your history contains your real conversations. Keep `BAKEOFF_DIR` outside any
> repository you publish. The repo's `.gitignore` already ignores `bakeoff-run/`, `corpus/`, `data/` and `results/`.

## Quick check (offline, 10 seconds)

```bash
export BAKEOFF_DIR=/tmp/bakeoff-sample BAKEOFF_DRY_RUN=1
python -m bakeoff.build_corpus --sample          # 10 synthetic episodes + 8 questions
for s in nomem grep vault; do
  python -m bakeoff.run_baselines ingest $s && python -m bakeoff.run_baselines ask $s
done
python -m bakeoff.judge nomem grep vault && python -m bakeoff.analyze
```

`BAKEOFF_DRY_RUN=1` replaces the LLM reader and judge with keyword stubs, so the scores test the plumbing and
mean nothing. CI runs this.

## A real run

1. **LLM endpoint.** Use any OpenAI-compatible endpoint. The published run sent everything to Claude Haiku through
   a local subscription proxy that accounted usage per tag.
   ```bash
   export BAKEOFF_LLM_BASE_URL='http://127.0.0.1:8898/{tag}/v1'   # {tag} -> <system>, <system>-reader, judge
   export BAKEOFF_LLM_API_KEY=...                                  # or any string for a local proxy
   export BAKEOFF_MODEL=claude-haiku-4-5
   pip install openai
   ```
2. **Corpus.** `python -m bakeoff.build_corpus --state-db ~/.hermes/state.db --days 30 [--notes-dir <md folder>]`.
   It reads read-only and applies the plugin's scrubber.
3. **Questions.** Write about 40 questions with gold answers, each citing the session it comes from. Mix the
   categories `policy`, `decision`, `kanban`, `changed` (only the newest value counts) and `abstain` (no answer
   exists). See `../report/questions_scrubbed.json` for the shape. Then **freeze them before running anything**:
   `python -m bakeoff.freeze my_questions.json`.
4. **Systems.** Run `python -m bakeoff.run_baselines ingest|ask nomem|grep|vault` for the three no-server systems.
   The six products are in `adapters/`, as run in the published test. Each needs that product installed:
   `honcho` and `memanto` use the Docker stacks in `stacks/`, `hindsight` uses `stacks/hindsight_daemon.sh`,
   `limbic` needs `LIMBIC_SRC` and `HERMES_AGENT_DIR`, and `byterover` needs the `brv` CLI. Each file's docstring
   gives its usage (`python -m bakeoff.adapters.<name> ...`).
5. **Grade.** Run `python -m bakeoff.judge <systems...>`, then `python -m bakeoff.analyze`. Hand-check a random
   sample. Put any grade you change in `results/hand_overrides.json`, so it is visible in the scorecard.

## Files

| File | Role |
|---|---|
| `common.py` | Paths (`BAKEOFF_DIR`), LLM client, the shared reader prompt, answer logging |
| `build_corpus.py` | History → `corpus/episodes.jsonl` (or `--sample`) |
| `freeze.py` | Freezes questions with the corpus hash |
| `run_baselines.py` | `nomem`, `grep` (ripgrep or a pure-Python fallback), `vault` (the plugin's index) |
| `adapters/` | Honcho, Hindsight, Memanto, Mem0, Limbic, ByteRover |
| `stacks/` | Docker Compose and daemon scripts for the server-based systems |
| `judge.py`, `analyze.py` | Grading and the scorecard |
| `sample/` | A synthetic corpus (fictional user, project and IDs) and 8 questions |
