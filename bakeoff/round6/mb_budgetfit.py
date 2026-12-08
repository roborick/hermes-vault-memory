"""Item 1, MemBukkit budget-fit arm. memory_search returns its top_k hits sorted by date (oldest first), not by
relevance, so cutting a deep (top_k 50) reply to the first N chars keeps the OLDEST facts, not the best ones. This arm
instead asks with the largest top_k whose reply fits the budget (8k: try 10,8,6,5,4,3,2,1; 33k: 50,40,30,25,20,15,10,8,
6,4,2,1), so the system's own relevance selection decides what goes in. Output: data/ctx/membukkit-best+fit@<8k|33k>.jsonl
    python r6/scripts/mb_budgetfit.py "<mcp server cmd>"
"""
import json
import shlex
import sys
import time

from bakeoff import common
from bakeoff.adapters.agentsview import MCP

LADDER = {"8k": (8000, [10, 8, 6, 5, 4, 3, 2, 1]), "33k": (33000, [50, 40, 30, 25, 20, 15, 10, 8, 6, 4, 2, 1])}


def main():
    mcp = MCP(shlex.split(sys.argv[1]))
    qs = common.questions()
    try:
        for b, (cap, ladder) in LADDER.items():
            out = common.DATA / "ctx" / f"membukkit-best+fit@{b}.jsonl"
            done = {json.loads(l)["qid"] for l in open(out)} if out.exists() else set()
            for q in qs:
                if q["id"] in done:
                    continue
                t0 = time.time()
                pick = None
                for k in ladder:
                    text, _ = mcp.call("memory_search", {"query": q["question"][:2000], "top_k": k})
                    if len(text) <= cap:
                        pick = (k, text)
                        break
                if pick is None:
                    pick = (1, text[:cap])
                rec = {"system": f"membukkit-best+fit@{b}", "qid": q["id"], "top_k": pick[0],
                       "context_chars": len(pick[1]), "context": pick[1], "secs": round(time.time() - t0, 2)}
                with open(out, "a") as f:
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                print(b, q["id"], "top_k", pick[0], len(pick[1]), flush=True)
    finally:
        mcp.close()


if __name__ == "__main__":
    main()
