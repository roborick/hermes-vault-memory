"""claude-mem search arm (round 4): its MCP server's documented "smart search" flow, run deterministically.

    search(query=<question>, project=<project>, limit=20)  ->  index with observation IDs
    get_observations(ids=<top 5 IDs from the index>)       ->  full observation text

The agent normally reads the index and picks IDs (and may call `timeline`); here the top 5 are taken in rank order so
every question gets the same one-shot treatment. Index + details go to the shared Haiku reader.

    CM_MCP="node .../mcp-server.cjs" CM_PROJECT=cm-project python -m bakeoff.adapters.claude_mem_mcp ask claude-mem+search
"""
from __future__ import annotations

import argparse
import os
import re
import shlex

from bakeoff.adapters.agentsview import MCP
from bakeoff.parallel import ask_all


def _text(res) -> str:
    return "\n".join(c.get("text", "") for c in (res or {}).get("content", []) if c.get("type") == "text")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("phase", choices=["ask"])
    ap.add_argument("system")
    ap.add_argument("--top", type=int, default=5)
    a = ap.parse_args()
    mcp = MCP(shlex.split(os.environ["CM_MCP"]))
    project = os.environ.get("CM_PROJECT", "")

    def recall(q):
        idx = _text(mcp.rpc("tools/call", {"name": "search", "arguments": {"query": q[:500], "project": project, "limit": 20}}))
        ids = []
        for m in re.finditer(r"#(\d+)\b", idx):
            if int(m.group(1)) not in ids:
                ids.append(int(m.group(1)))
        det = ""
        if ids:
            det = _text(mcp.rpc("tools/call", {"name": "get_observations",
                                               "arguments": {"ids": ids[: a.top], "project": project}}))
        return f"## search index\n\n{idx}\n\n## observations\n\n{det}".strip(), None

    try:
        ask_all(a.system, recall, workers=1)
    finally:
        mcp.close()


if __name__ == "__main__":
    main()
