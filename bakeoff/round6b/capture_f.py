"""Arm F: okf-agent-memory v0.9.1 (github.com/okf-memory/okf-agent-memory, MIT, Go) as the retriever.

  python capture_f.py <bundle_arm>     e.g. D  -> data/ctx/F-D@pad.jsonl

`okf search <question> <bundle> --scope project --limit 40 --json` ranks concepts with its own in-memory BM25 (it reads
title, description, tags, id and body). It runs as the release binary (sha256 3d46b23c...), inside sandbox-exec with
outbound network denied and writes limited to the run dir, HOME = run dir/home. Its ranking is rendered exactly like
the other arms: per hit, the 6,000-char best keyword window of the full file, same header shape.
"""
import json
import subprocess
import sys

from vault_memory.index import best_window
from okfcommon import B6, DATA, STOP, TOP_K, PER_FILE, capture

arm = sys.argv[1]
root = DATA / arm / "bundle"
CMD = ["sandbox-exec", "-D", f"SANDBOX_ROOT={B6}", "-f", str(B6 / "scripts" / "sandbox.sb"),
       "env", f"HOME={B6 / 'home'}", str(B6 / "bin" / "okf"), "search"]


def recall(q: str) -> str:
    r = subprocess.run(CMD + [q, str(root), "--scope", "project", "--limit", str(TOP_K), "--json"],
                       capture_output=True, text=True, cwd=B6 / "home", timeout=60)
    hits = json.loads(r.stdout or "[]") or []
    out = []
    for i, h in enumerate(hits, 1):
        p = root / (h["concept_id"] + ".md")
        text = p.read_text()
        date = ((h.get("staleness") or {}).get("last_touched_at") or "")[:10]
        out.append(f"### [{i}] {h.get('title')}\nnote: {h['concept_id']}.md | date: {date} | okf_score: {h.get('score')}\n\n"
                   f"{best_window(text, q, PER_FILE, STOP)}")
    return "\n\n".join(out)


capture(f"F-{arm}", None, fn=recall)
