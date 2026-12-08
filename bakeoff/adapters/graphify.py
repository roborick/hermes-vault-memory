"""graphify (Graphify-Labs/graphify) adapter: recall with its own `graphify query` CLI, then the shared Haiku reader.

Round 4. graphify is a knowledge-graph builder made for codebases. Here it was pointed at the vault's markdown
(the same 321 files the vault control indexes). `graphify extract` made the graph: an AST pass (nothing to parse in
markdown) plus a semantic LLM pass through the bake-off proxy (Haiku). Recall is its documented question path:

    graphify query "<question>" --graph graph.json     # BFS from keyword-matched nodes, default depth 2, budget 2000

Two arms:
  graphify          the query output alone (nodes + edges + source note paths, no note text)
  graphify+vault    query output first, then the vault FTS top hits (the combined arm in spec 4116)

    GRAPHIFY_BIN=... GRAPHIFY_GRAPH=... python -m bakeoff.adapters.graphify ask graphify|graphify+vault
"""
from __future__ import annotations

import argparse
import os
import subprocess

from bakeoff.parallel import ask_all


def graph_recall(q: str) -> str:
    r = subprocess.run([os.environ.get("GRAPHIFY_BIN", "graphify"), "query", q, "--graph", os.environ["GRAPHIFY_GRAPH"]],
                       capture_output=True, text=True, timeout=120)
    # exit 4 = no node matched: an honest empty recall
    return r.stdout.strip() if r.returncode in (0, 3) else ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("phase", choices=["ask"])
    ap.add_argument("system", choices=["graphify", "graphify+vault"])
    ap.add_argument("--fresh", action="store_true")
    a = ap.parse_args()
    idx = None
    if a.system == "graphify+vault":
        from bakeoff.run_baselines import INDEX, STOP, VAULT, VaultIndex, vault_recall

        idx = VaultIndex(VAULT, INDEX, stop=STOP)

    def recall(q):
        g = graph_recall(q)
        if idx is None:
            return g, None
        v = vault_recall(q, idx)
        return f"## graphify query\n\n{g or '(no graph match)'}\n\n## vault search\n\n{v}", None

    ask_all(a.system, recall, fresh=a.fresh)


if __name__ == "__main__":
    main()
