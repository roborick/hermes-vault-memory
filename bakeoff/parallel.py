"""Run the reader for many questions at once while keeping each recall timed on its own.

The reader is the slow part (one LLM call per question). ``ask_all`` does every recall first, one at a time, so
recall latency is measured without contention, then sends the reader calls through a thread pool. Already answered
questions in results/<system>_answers.jsonl are kept and skipped, so an interrupted run can be resumed.
"""
from __future__ import annotations

import json
import time
from concurrent.futures import ThreadPoolExecutor

from . import common


def done_qids(system: str) -> set[str]:
    p = common.RESULTS / f"{system}_answers.jsonl"
    if not p.exists():
        return set()
    return {json.loads(line)["qid"] for line in open(p)}


def ask_all(system: str, recall_fn, workers: int = 3, fresh: bool = False) -> None:
    """recall_fn(question_text) -> (context, native_answer_or_None)."""
    common.ensure_dirs()
    p = common.RESULTS / f"{system}_answers.jsonl"
    if fresh and p.exists():
        p.unlink()
    skip = done_qids(system)
    jobs = []
    for q in common.questions():
        if q["id"] in skip:
            continue
        t = time.time()
        ctx, native = recall_fn(q["question"])
        jobs.append((q, ctx, time.time() - t, native))
        print(f"{q['id']} recall={jobs[-1][2] * 1000:.0f}ms ctx={len(ctx)}", flush=True)

    def run(j):
        q, ctx, secs, native = j
        rec = common.answer_with_reader(system, q, ctx or "(no memory available)", secs, native_answer=native)
        print(f"{q['id']} -> {rec['answer'][:100]}", flush=True)

    with ThreadPoolExecutor(1 if common.DRY_RUN else workers) as ex:
        list(ex.map(run, jobs))
