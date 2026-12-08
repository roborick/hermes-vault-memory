"""Round 5: store-and-search arms for memory systems that Hermes reaches over MCP (Uteke, Brutha).

Ingest replays the corpus oldest item first, like ``bakeoff.replay``: every note is one call of the store tool (a
memory write), and every chat or Kanban turn is either one store call ("<user>: …\\n\\nHermes: …", as an agent that saves
each turn would) or, with ``--capture``, two calls of a capture tool (role user, role assistant, same session id).
Ask sends each frozen question to a search tool once and hands its text to the shared Haiku reader.

    python -m bakeoff.adapters.mcp_store ingest uteke-remember --mcp "uteke-mcp --store S" \\
        --tool uteke_remember --arg content --extra '{"tags": ["bakeoff"]}'
    python -m bakeoff.adapters.mcp_store ingest uteke-capture --mcp "…" --note-tool uteke_remember \\
        --capture uteke_capture
    python -m bakeoff.adapters.mcp_store ask uteke-remember+tool --mcp "…" --tool uteke_recall --arg query \\
        --extra '{"limit": 10}'

The MCP client is the harness's own minimal stdio client (bakeoff.adapters.agentsview.MCP), not Hermes' MCP
client: the tool calls and their arguments are the ones a Hermes agent would send.
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import shlex
import time

from bakeoff import common
from bakeoff.adapters.agentsview import MCP
from bakeoff.parallel import ask_all


def _items():
    return json.load(open(common.ROOT / "corpus" / "replay_items.json"))


def ingest(a, mcp):
    extra = json.loads(a.extra)
    note_tool = a.note_tool or a.tool
    stats = collections.Counter()
    errs = collections.Counter()
    lat = []
    log_p = common.RESULTS / f"{a.system}_ingest_log.jsonl"
    start = 0
    if log_p.exists():  # resume after a crash: items already logged are done
        start = sum(1 for _ in open(log_p))
    items = _items()[: a.limit or None]
    t0 = time.time()

    def call(name, args):
        t = time.time()
        try:
            text, raw = mcp.call(name, args)
            bad = bool(raw.get("isError"))
        except RuntimeError as e:
            text, bad = str(e), True
        lat.append(time.time() - t)
        stats["calls"] += 1
        if bad:
            stats["errors"] += 1
            errs[text[:80]] += 1
        return text

    for idx in range(start, len(items)):
        it = items[idx]
        t1 = time.time()
        if it["type"] == "note":
            call(note_tool, {**extra, a.arg: it["content"]})
        else:
            sid = f"r5-{it['type']}-{idx:04d}"
            for k, t in enumerate(it["turns"]):
                if a.capture:
                    call(a.capture, {"content": t["user"], "role": "user", "session_id": sid, "source": "hermes"})
                    call(a.capture, {"content": t["assistant"], "role": "assistant", "session_id": sid,
                                     "source": "hermes"})
                else:
                    call(a.tool, {**extra, a.arg: f"{common.USER_LABEL}: {t['user']}\n\nHermes: {t['assistant']}"})
        with open(log_p, "a") as f:
            f.write(json.dumps({"idx": idx, "type": it["type"], "secs": round(time.time() - t1, 3)}) + "\n")
        if idx % 25 == 0:
            print(f"[{idx}/{len(items)}] {dict(stats)} {time.time() - t0:.0f}s", flush=True)
    lat.sort()
    rep = {"system": a.system, "wall_secs": round(time.time() - t0, 1), "items": len(items) - start, **stats,
           "call_p50_s": round(lat[len(lat) // 2], 3) if lat else None,
           "call_p95_s": round(lat[int(len(lat) * 0.95)], 3) if lat else None,
           "errors_by_text": dict(errs.most_common(20))}
    json.dump(rep, open(common.RESULTS / f"{a.system}_ingest.json", "w"), indent=1)
    print(json.dumps(rep, indent=1))


def ingest_docs(a, mcp):
    """One call of --tool per vault markdown file (--docs DIR), oldest file name first: {slug, title, content}."""
    import pathlib
    import re

    root = pathlib.Path(a.docs)
    files = sorted(root.rglob("*.md"))[: a.limit or None]
    extra = json.loads(a.extra)
    stats, errs, lat = collections.Counter(), collections.Counter(), []
    t0 = time.time()
    for k, f in enumerate(files):
        text = f.read_text(errors="replace")
        m = re.search(r"^# (.+)$", text, re.M)
        slug = re.sub(r"[^a-z0-9-]+", "-", str(f.relative_to(root).with_suffix("")).lower()).strip("-")[:120]
        t = time.time()
        try:
            out, raw = mcp.call(a.tool, {**extra, "slug": slug, "title": (m.group(1) if m else f.stem)[:200],
                                         "content": text})
            bad = bool(raw.get("isError"))
        except RuntimeError as e:
            out, bad = str(e), True
        lat.append(time.time() - t)
        stats["calls"] += 1
        if bad:
            stats["errors"] += 1
            errs[out[:80]] += 1
        if k % 25 == 0:
            print(f"[{k}/{len(files)}] {dict(stats)} {time.time() - t0:.0f}s", flush=True)
    lat.sort()
    rep = {"system": a.system, "wall_secs": round(time.time() - t0, 1), "files": len(files), **stats,
           "call_p50_s": round(lat[len(lat) // 2], 3) if lat else None,
           "call_p95_s": round(lat[int(len(lat) * 0.95)], 3) if lat else None,
           "errors_by_text": dict(errs.most_common(20))}
    json.dump(rep, open(common.RESULTS / f"{a.system}_ingest.json", "w"), indent=1)
    print(json.dumps(rep, indent=1))


def ask(a, mcp):
    extra = json.loads(a.extra)

    if a.warmup:  # one untimed-for-score call first: a server that (re)builds its index at start answers it last
        t = time.time()
        mcp.call(a.tool, {**extra, a.arg: "warm-up query"})
        json.dump({"system": a.system, "cold_start_first_call_secs": round(time.time() - t, 1)},
                  open(common.RESULTS / f"{a.system}_coldstart.json", "w"))
        print(f"warm-up {time.time() - t:.1f}s", flush=True)

    def recall(q):
        text, _ = mcp.call(a.tool, {**extra, a.arg: q[:2000]})
        if a.results_only:  # JSON reply: keep only the ranked hits' text, drop linked/graph context and metadata
            try:
                hits = json.loads(text).get(a.results_only) or []
                text = "\n\n".join(f"[{i + 1}] {h.get('created_at', '')} {h.get('content', '')}"
                                     for i, h in enumerate(hits))
            except (ValueError, AttributeError):
                pass
        return text, None

    ask_all(a.system, recall, workers=3)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("phase", choices=["ingest", "ingest-docs", "ask"])
    ap.add_argument("system")
    ap.add_argument("--mcp", required=True, help="server command line")
    ap.add_argument("--tool", default="")
    ap.add_argument("--arg", default="content")
    ap.add_argument("--extra", default="{}", help="JSON args added to every call of --tool / --note-tool")
    ap.add_argument("--note-tool", default="")
    ap.add_argument("--capture", default="", help="capture tool for turns (role + session_id)")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--docs", default="", help="ingest-docs: markdown directory")
    ap.add_argument("--results-only", default="", help="ask: JSON key of the ranked hits; pass only their content")
    ap.add_argument("--warmup", action="store_true", help="ask: one warm-up search before the timed questions")
    a = ap.parse_args()
    common.ensure_dirs()
    mcp = MCP(shlex.split(a.mcp))
    try:
        {"ingest": ingest, "ingest-docs": ingest_docs, "ask": ask}[a.phase](a, mcp)
    finally:
        mcp.close()
        if mcp.err:
            open(common.RESULTS.parent / "logs" / f"{a.system}_{a.phase}_mcp_stderr.log", "a").write("".join(mcp.err))


if __name__ == "__main__":
    os.environ.setdefault("PYTHONUNBUFFERED", "1")
    main()
