"""Round 5: Uteke document arm, read the documented way: uteke_recall(type=doc) to find sections, then
uteke_doc_get on the top distinct documents (full markdown), as an agent with the MCP tools would.

    UTEKE_ARM=uteke-doc python -m bakeoff.adapters.uteke_docget <system> <uteke-mcp> [--docs 5]

Recall alone returns section headings with ~200-character snippets; this variant measures the store when the
reader gets the whole matching notes. Context is capped at 24,000 characters, in rank order.
"""
from __future__ import annotations

import argparse
import re

from bakeoff.adapters.agentsview import MCP
from bakeoff.parallel import ask_all

SLUG = re.compile(r"\(slug: ([^)\s]+)\)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("system")
    ap.add_argument("mcp")
    ap.add_argument("--docs", type=int, default=5)
    ap.add_argument("--cap", type=int, default=24000)
    a = ap.parse_args()
    m = MCP([a.mcp])

    def recall(q):
        text, _ = m.call("uteke_recall", {"query": q[:2000], "limit": 20, "type": "doc"})
        slugs: list[str] = []
        for s in SLUG.findall(text):
            if s not in slugs:
                slugs.append(s)
        parts = []
        for s in slugs[: a.docs]:
            body, _ = m.call("uteke_doc_get", {"id_or_slug": s})
            parts.append(body)
        return "\n\n".join(parts)[: a.cap], None

    ask_all(a.system, recall, workers=3)
    m.close()


if __name__ == "__main__":
    main()
