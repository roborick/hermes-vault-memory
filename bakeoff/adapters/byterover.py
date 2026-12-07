"""ByteRover adapter: isolated HOME + project dir, LLM = openai-compatible provider pointed at BAKEOFF_LLM_BASE_URL.
ingest: one `brv curate` per episode (date header + text, like the Hermes plugin's sync_turn but whole episode), in order,
        with a small pool of concurrent curates (brv daemon queues tasks).
ask:    `brv query` (= what the Hermes plugin's prefetch injects) -> context, then common reader."""
import argparse
import json
import os
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor

from bakeoff import common  # noqa: E402

B = common.DATA / "byterover"
ENV = {k: v for k, v in os.environ.items() if not k.startswith(("ANTHROPIC_", "OPENAI_"))}
ENV.update(HOME=str(B / "home"), BRV_WEBUI_PORT="7790")


def brv(args, timeout=900, project="project"):
    t = time.time()
    p = subprocess.run(["brv", *args], cwd=B / project, env=ENV, capture_output=True, text=True, timeout=timeout)
    return p.returncode, p.stdout, p.stderr, time.time() - t


def doc_text(ep, cap):
    head = f"[Source: {ep['kind']} {ep['doc']} | date {ep['date']} | title {ep.get('title','')}]\n"
    return (head + ep["text"][:cap]).replace("\x00", "")


def cmd_ingest(a):
    eps = list(common.episodes())[: a.limit] if a.limit else list(common.episodes())
    if a.only:
        eps = [e for e in eps if e["n"] in a.only]
    log = common.IngestLog(a.system + ("_retry" if a.only else ""))

    def one(ep):
        for attempt in range(3):
            try:
                rc, out, err, secs = brv(["curate", "--", doc_text(ep, a.cap)], project=a.project)
                ok = rc == 0 and "error" not in (out[-300:] + err[-300:]).lower()
                if ok or attempt == 2:
                    return ep["n"], secs, ok, None if ok else (err or out)[-300:]
            except subprocess.TimeoutExpired:
                if attempt == 2:
                    return ep["n"], 900, False, "timeout"
            time.sleep(10)

    with ThreadPoolExecutor(a.workers) as ex:
        futs = []
        for ep in eps:
            futs.append(ex.submit(one, ep))
            time.sleep(a.stagger)  # keep roughly timestamp order
        for f in futs:
            n, secs, ok, err = f.result()
            log.add(n, secs, ok, err)
            print(f"ep {n:4d} {secs:6.1f}s {'OK' if ok else 'FAIL ' + str(err)[:120]}", flush=True)
            log.save(workers=a.workers, cap_chars=a.cap, project=a.project)
    log.save(workers=a.workers, cap_chars=a.cap, project=a.project)


def cmd_ask(a):
    out_path = common.RESULTS / f"{a.system}_answers.jsonl"
    if out_path.exists() and not a.only_q:
        out_path.unlink()
    for q in common.questions():
        if a.only_q and q["id"] not in a.only_q:
            continue
        for attempt in range(3):
            rc, out, err, secs = brv(["query", "--", q["question"]], project=a.project, timeout=600)
            ctx = (out or "").replace("Thinking...", "").strip()
            if rc == 0 and len(ctx) > 50 and "Connection lost" not in ctx:
                break
            time.sleep(10)
        if rc != 0 or len(ctx) <= 50:
            ctx = ctx or f"[brv query failed rc={rc}: {(err or '')[-200:]}]"
        rec = common.answer_with_reader(a.system, q, ctx, secs, native_answer=ctx[:4000])
        print(json.dumps({"qid": q["id"], "recall_secs": round(secs, 1), "answer": rec["answer"][:150]}), flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["ingest", "ask"])
    ap.add_argument("--limit", type=int)
    ap.add_argument("--only", type=int, nargs="*")
    ap.add_argument("--only-q", nargs="*")
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--stagger", type=float, default=2.0)
    ap.add_argument("--cap", type=int, default=12000)
    ap.add_argument("--project", default="project")
    ap.add_argument("--system", default="byterover")
    a = ap.parse_args()
    (B / a.project).mkdir(parents=True, exist_ok=True)
    {"ingest": cmd_ingest, "ask": cmd_ask}[a.cmd](a)


if __name__ == "__main__":
    main()
