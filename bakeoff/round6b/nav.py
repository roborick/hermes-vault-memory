"""Arm E: agent navigation. No BM25. The Haiku reader starts from the bundle's root index.md and opens files itself.

  python nav.py <bundle_arm> [workers]      (default bundle D = distilled concepts + raw OKF sessions)

Rules (fixed for every question):
- the root index.md is shown up front (it counts as open #1);
- each turn the model replies with JSON: {"action": "open", "path": ..., "offset": 0} or {"action": "answer", "text": ...};
- an open returns at most 6,000 chars of the file starting at `offset` (a directory opens its index.md);
- cap: 12 opens and 33,000 chars of opened text in total (the round-6 33k reader budget); then one forced answer turn.
Same READER_SYSTEM rules as every other arm, then the same Haiku judge. Results -> results/r6_answers.jsonl (arm E@nav),
trace -> results/nav_trace.jsonl.
"""
from __future__ import annotations

import json
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from bakeoff import common
from bakeoff.judge import grade
from okfcommon import B6, DATA, questions

MAX_OPENS, MAX_CHARS, PER_OPEN = 12, 33000, 6000
OUT = B6 / "results" / "r6_answers.jsonl"
TRACE = B6 / "results" / "nav_trace.jsonl"
_lock = threading.Lock()

NAV = """

You do not get the memory context up front. Instead you can read a knowledge bundle in Open Knowledge Format: a directory \
of Markdown files with YAML frontmatter. index.md files list what is in a directory (progressive disclosure); log.md lists \
dated changes, newest first; concept files link to related concepts and to the source sessions they came from.

Each turn reply with JSON only, one of:
{"action": "open", "path": "<path from the bundle root, or a link target exactly as written>", "offset": 0}
{"action": "answer", "text": "<your final answer>"}
An open returns up to 6,000 chars from `offset` (use a larger offset to read further into a long file); opening a \
directory returns its index.md. You can open at most 12 files and read at most 33,000 chars in total. Answer as soon as \
what you have read answers the question; when budget runs out you must answer with what you have."""


def resolve(root: Path, raw: str, cur: Path | None) -> Path | None:
    raw = raw.strip().split("#")[0].strip()
    m = re.match(r"^\[.*?\]\((.*)\)$", raw)
    if m:
        raw = m.group(1)
    cands = []
    if raw.startswith("/"):
        cands.append(root / raw.lstrip("/"))
    else:
        if cur is not None:
            cands.append(cur.parent / raw)
        cands.append(root / raw)
    for c in cands:
        try:
            c = c.resolve()
            c.relative_to(root.resolve())
        except (ValueError, OSError):
            continue
        if c.is_dir() and (c / "index.md").exists():
            return c / "index.md"
        if c.is_file():
            return c
        if c.with_suffix(".md").is_file():
            return c.with_suffix(".md")
    return None


def ask(root: Path, q: dict) -> dict:
    client = common.llm_client("E-nav")
    rp = root / "index.md"
    first = rp.read_text()[:PER_OPEN]
    seen = [f"<<< opened index.md (chars 0-{len(first)} of {len(rp.read_text())}) >>>\n{first}"]
    trace, used, opens, cur = [{"open": "index.md", "chars": len(first)}], len(first), 1, rp
    tok_in = tok_out = calls = 0
    t0 = time.time()
    answer = None
    while True:
        left_o, left_c = MAX_OPENS - opens, MAX_CHARS - used
        force = left_o <= 0 or left_c <= 200
        msg = (f"Question: {q['question']}\n\nFiles read so far:\n\n" + "\n\n".join(seen) +
               (f"\n\nOpens left: {left_o}. Chars left: {left_c}. Next action (JSON only):" if not force else
                "\n\nNo budget left. Reply now with {\"action\": \"answer\", \"text\": ...} (JSON only)."))
        r = None
        for attempt in range(3):
            try:
                r = client.chat.completions.create(model=common.MODEL, response_format={"type": "json_object"},
                                                   messages=[{"role": "system", "content": common.READER_SYSTEM + NAV},
                                                             {"role": "user", "content": msg}])
                break
            except Exception as ex:  # noqa: BLE001
                print("retry", q["id"], ex, flush=True)
                time.sleep(5)
        if r is None:
            answer = "I don't know."
            trace.append({"error": "llm failed"})
            break
        calls += 1
        tok_in += r.usage.prompt_tokens
        tok_out += r.usage.completion_tokens
        txt = r.choices[0].message.content or ""
        try:
            a = json.loads(re.search(r"\{.*\}", txt, re.S).group(0))
        except (AttributeError, ValueError):
            a = {"action": "answer", "text": txt.strip()}
        if a.get("action") == "answer" or force:
            answer = str(a.get("text") or a.get("answer") or "I don't know.").strip()
            break
        path = resolve(root, str(a.get("path", "")), cur)
        opens += 1
        if path is None:
            seen.append(f"<<< open {a.get('path')!r}: not found >>>")
            trace.append({"open": a.get("path"), "found": False})
            continue
        full = path.read_text()
        off = max(0, int(a.get("offset") or 0))
        chunk = full[off:off + min(PER_OPEN, MAX_CHARS - used)]
        used += len(chunk)
        cur = path
        rel = path.relative_to(root.resolve()).as_posix()
        seen.append(f"<<< opened {rel} (chars {off}-{off + len(chunk)} of {len(full)}) >>>\n{chunk}")
        trace.append({"open": rel, "offset": off, "chars": len(chunk)})
    return {"answer": answer, "trace": trace, "opens": opens, "chars_read": used, "calls": calls,
            "tok_in": tok_in, "tok_out": tok_out, "secs": round(time.time() - t0, 1)}


def main():
    arm = sys.argv[1] if len(sys.argv) > 1 else "D"
    workers = int(sys.argv[2]) if len(sys.argv) > 2 else 3
    root = DATA / arm / "bundle"
    name = f"E-{arm}@nav"
    done = set()
    if OUT.exists():
        for l in open(OUT):
            r = json.loads(l)
            if r["arm"] == name and r["label"] != "ERROR":
                done.add(r["qid"])
    qs = [q for q in questions() if q["id"] not in done]
    print(len(qs), "questions", flush=True)

    def run(q):
        res = ask(root, q)
        g = grade(q, res["answer"])
        rec = {"system": f"E-{arm}", "arm": name, "qid": q["id"], "category": q["category"],
               "context_chars": res["chars_read"], "answer": res["answer"], "label": g.get("label"), "why": g.get("why", "")}
        with _lock:
            with open(OUT, "a") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            with open(TRACE, "a") as f:
                f.write(json.dumps({"arm": name, "qid": q["id"], **{k: v for k, v in res.items() if k != "answer"}}) + "\n")
        print(name, q["id"], rec["label"], res["opens"], res["chars_read"], flush=True)

    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(run, qs))


if __name__ == "__main__":
    main()
