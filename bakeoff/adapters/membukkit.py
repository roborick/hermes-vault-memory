"""Round 5b: MemBukkit (memseekai/membukkit 0.1.1) through its own stdio MCP server.

Ingest is not here: MemBukkit stores are filled by the round's own script (one `Memory.add` per session or note, the
code behind the MCP tool memory_add, with the original dates). This adapter asks.

    python -m bakeoff.adapters.membukkit search <system> --mcp "<server cmd>" [--top-k 10]
    python -m bakeoff.adapters.membukkit ask    <system> --mcp "<server cmd>"

search: memory_search(query) once per frozen question; its JSON reply (top_k hits, dated, with status) goes to the
        shared Haiku reader unchanged, like every other "+ tool" arm.
ask:    memory_ask(query), MemBukkit's own answer from its own reader (the LLM the server was started with). The
        answer is recorded as the native answer and graded on its own; the evidence part of the reply (everything but
        the answer) also goes to the shared reader. Recall time here includes MemBukkit's own reader call.
"""
from __future__ import annotations

import argparse
import json
import os
import shlex

from bakeoff import common
from bakeoff.adapters.agentsview import MCP
from bakeoff.parallel import ask_all


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("phase", choices=["search", "ask"])
    ap.add_argument("system")
    ap.add_argument("--mcp", required=True)
    ap.add_argument("--top-k", type=int, default=0, help="search: top_k (0 = the tool default, 10)")
    a = ap.parse_args()
    common.ensure_dirs()
    mcp = MCP(shlex.split(a.mcp))
    meta = []

    def search(q):
        args = {"query": q[:2000]}
        if a.top_k:
            args["top_k"] = a.top_k
        text, _ = mcp.call("memory_search", args)
        try:
            d = json.loads(text)
            meta.append({"q": q[:60], "hits": len(d.get("hits", [])), "est_reader_tokens": d.get("est_reader_tokens"),
                         "n_scanned": d.get("n_scanned"), "n_facts": d.get("n_facts"),
                         "statuses": [h.get("status") for h in d.get("hits", [])]})
        except ValueError:
            meta.append({"q": q[:60], "parse_error": text[:200]})
        return text, None

    def ask(q):
        text, _ = mcp.call("memory_ask", {"query": q[:2000]})
        try:
            d = json.loads(text)
        except ValueError:
            meta.append({"q": q[:60], "parse_error": text[:200]})
            return text, text
        answer = d.pop("answer", None)
        meta.append({"q": q[:60], "est_reader_tokens": d.get("est_reader_tokens"), "usage": d.get("usage"),
                     "n_scanned": d.get("n_scanned"), "n_facts": d.get("n_facts"), "model": d.get("model"),
                     "evidence": len(d.get("evidence", [])),
                     "statuses": [e.get("status") for e in d.get("evidence", [])]})
        return json.dumps(d, ensure_ascii=False, indent=2), (answer or "")

    try:
        ask_all(a.system, search if a.phase == "search" else ask, workers=3)
    finally:
        mcp.close()
        with open(common.RESULTS / f"{a.system}_recall_meta.jsonl", "a") as f:
            for m in meta:
                f.write(json.dumps(m) + "\n")
        if mcp.err:
            open(common.RESULTS.parent / "logs" / f"{a.system}_mcp_stderr.log", "a").write("".join(mcp.err))


if __name__ == "__main__":
    os.environ.setdefault("PYTHONUNBUFFERED", "1")
    main()
