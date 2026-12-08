"""agentsview (kenn-io/agentsview) adapter: recall through its MCP "memory" profile, then the shared Haiku reader.

Round 4. agentsview needs no LLM to ingest. It syncs Hermes' own session store (state.db, written turn by turn by
``bakeoff.replay_store ingest``) into its SQLite archive, with FTS5 and optional local embeddings.

Recall follows the workflow in its bundled guide ``agentsview-finding-history`` (served by the MCP memory profile):
  1. search_content(pattern=<question>, mode="hybrid", scope="all", limit=10, include_active/one_shot/automated=true)
  2. get_messages(session_id, around=<hit ordinal>) for the top 3 distinct sessions (the guide says 2-5)
The reader gets both tool outputs verbatim. Without a vector index, hybrid falls back to keyword (FTS) matches and
reports effective_mode "hybrid_keyword"; that is the FTS arm. With ``agentsview index embeddings build`` done it
is the FTS + embeddings arm.

    AGENTSVIEW_BIN=... AGENTSVIEW_DATA_DIR=... python -m bakeoff.adapters.agentsview ask <system-name> [--sessions 3]
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import threading

from bakeoff import common
from bakeoff.parallel import ask_all


class MCP:
    """Minimal MCP stdio client (newline-delimited JSON-RPC)."""

    def __init__(self, argv):
        self.p = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  text=True, bufsize=1)
        self.n = 0
        self.err: list[str] = []
        threading.Thread(target=lambda: self.err.extend(self.p.stderr), daemon=True).start()
        self.rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                "clientInfo": {"name": "bakeoff", "version": "4"}})
        self.p.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
        self.p.stdin.flush()

    def rpc(self, method, params):
        self.n += 1
        self.p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": self.n, "method": method, "params": params}) + "\n")
        self.p.stdin.flush()
        while True:
            line = self.p.stdout.readline()
            if not line:
                raise RuntimeError("MCP server exited: " + "".join(self.err[-10:]))
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                continue
            if msg.get("id") == self.n:
                if "error" in msg:
                    raise RuntimeError(json.dumps(msg["error"]))
                return msg["result"]

    def call(self, name, args) -> tuple[str, dict]:
        r = self.rpc("tools/call", {"name": name, "arguments": args})
        return "\n".join(c.get("text", "") for c in r.get("content", []) if c.get("type") == "text"), r

    def close(self):
        try:
            self.p.stdin.close()
            self.p.wait(timeout=10)
        except Exception:  # noqa: BLE001
            self.p.kill()


SEARCH = dict(mode="hybrid", scope="all", limit=10, include_active=True, include_one_shot=True,
              include_automated=True)


def recall(m: MCP, question: str, sessions: int = 3, log=None) -> str:
    txt, r = m.call("search_content", dict(pattern=question, **SEARCH))
    data = r.get("structuredContent") or json.loads(txt or "{}")
    parts = [f"[search_content result]\n{txt}"]
    seen: list[tuple[str, int]] = []
    for hit in data.get("matches", []):
        sid = hit.get("session_id")
        if sid and sid not in [s for s, _ in seen]:
            seen.append((sid, int(hit.get("ordinal") or 0)))
        if len(seen) >= sessions:
            break
    for sid, ordinal in seen:
        out, _ = m.call("get_messages", {"session_id": sid, "around": ordinal})
        parts.append(f"[get_messages {sid} around {ordinal}]\n{out}")
    if log is not None:
        log.write(json.dumps({"q": question[:80], "effective_mode": data.get("effective_mode"),
                              "coverage": data.get("coverage"), "hits": len(data.get("matches", [])),
                              "sessions_read": [s for s, _ in seen]}) + "\n")
    return "\n\n".join(parts)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("phase", choices=["ask"])
    ap.add_argument("system")
    ap.add_argument("--sessions", type=int, default=3)
    ap.add_argument("--fresh", action="store_true")
    a = ap.parse_args()
    binary = os.environ.get("AGENTSVIEW_BIN", "agentsview")
    m = MCP([binary, "mcp", "--profile", "memory"])
    status, _ = m.call("get_memory_status", {})
    print("memory status:", status, flush=True)
    log = open(common.RESULTS / f"{a.system}_recall_log.jsonl", "a")
    try:
        ask_all(a.system, lambda q: (recall(m, q, a.sessions, log), None), fresh=a.fresh)
    finally:
        log.close()
        m.close()


if __name__ == "__main__":
    main()
