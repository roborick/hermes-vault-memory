"""Round 6 context capture: run any bake-off adapter unchanged, but instead of calling the reader, save the FULL
retrieved context (no 8,000-char cut) per question to $BAKEOFF_DIR/data/ctx/<system>.jsonl.

  python -I r6cap.py <module> <adapter argv...>      e.g. r6cap.py bakeoff.adapters.mcp_store ask brutha-docs@pad ...

Works because every adapter hands its context to bakeoff.common.answer_with_reader (directly or via parallel.ask_all).
Questions already captured for that system are skipped (resume-safe). The reader/judge run later, in r6_read.py.
"""
import json
import os
import runpy
import sys
import threading

from bakeoff import common

_lock = threading.Lock()


def _done(system):
    p = common.DATA / "ctx" / f"{system}.jsonl"
    try:
        return {json.loads(l)["qid"] for l in open(p)}
    except FileNotFoundError:
        return set()


def capture(system, q, context, recall_secs, native_answer=None):
    text = context if isinstance(context, str) else json.dumps(context, ensure_ascii=False)
    rec = {"system": system, "qid": q["id"], "recall_secs": round(recall_secs, 3), "context_chars": len(text),
           "context": text, "native_answer": native_answer}
    p = common.DATA / "ctx" / f"{system}.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    with _lock, open(p, "a") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(f"captured {system} {q['id']} ctx={len(text)} recall={recall_secs:.2f}s", flush=True)
    return {"answer": "(captured)"}


_orig_questions = common.questions


def questions():
    # skip already-captured questions for the system named in argv (resume)
    sysname = next((a for a in sys.argv[1:] if "@" in a), None)
    done = _done(sysname) if sysname else set()
    pre = os.environ.get("R6_QPREFIX", "")  # e.g. "N" = only the 20 new questions
    return [q for q in _orig_questions() if q["id"] not in done and q["id"].startswith(pre)]


common.answer_with_reader = capture
common.questions = questions

if __name__ == "__main__":
    mod = sys.argv[1]
    sys.argv = [mod] + sys.argv[2:]
    runpy.run_module(mod, run_name="__main__", alter_sys=True)
