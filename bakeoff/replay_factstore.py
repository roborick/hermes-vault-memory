"""Round 5: an upper-bound arm for tool-only stores. Stores every note and every turn through the provider's own
"add" tool, as if a live agent saved everything, in pieces that fit the tool's size limit.

Holographic stores nothing from a replay on its defaults: its hooks only write with ``auto_extract`` or
``mirror_memory_writes`` on, and a fact may hold at most 1,000 characters. This arm goes through the same Hermes
``MemoryManager.handle_tool_call`` path an agent's ``fact_store(action="add")`` call takes, oldest item first, one
manager per session. Pieces are cut on blank lines, then lines, then hard at ``--max-chars``. Every refusal is
counted by its reason (the tool's own screen decides; nothing is retried or rewritten).

    python -m bakeoff.replay_factstore --system holo-factstore --provider holographic --home /path/home \\
        --tool fact_store --tool-args '{"action": "add", "category": "project"}' --arg content --max-chars 1000
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import time
from pathlib import Path

from bakeoff import common
from bakeoff.replay import Replayer, _drain_provider_threads


def pieces(text: str, n: int) -> list[str]:
    """Greedy: whole paragraphs while they fit, else whole lines, else hard cuts of a line."""
    units = []
    for block in text.replace("\r", "").split("\n\n"):
        if len(block) <= n:
            units.append(block)
            continue
        for line in block.split("\n"):
            units += [line[i:i + n] for i in range(0, len(line), n)] or [""]
    out, cur = [], ""
    for u in units:
        if cur and len(cur) + 2 + len(u) > n:
            out.append(cur)
            cur = ""
        cur = f"{cur}\n\n{u}" if cur else u
    out.append(cur)
    return [p.strip() for p in out if p.strip()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--system", required=True)
    ap.add_argument("--provider", required=True)
    ap.add_argument("--home", required=True)
    ap.add_argument("--tool", required=True)
    ap.add_argument("--tool-args", default="{}")
    ap.add_argument("--arg", default="content")
    ap.add_argument("--max-chars", type=int, default=1000)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--turn-timeout", type=float, default=900.0)
    a = ap.parse_args()
    a.user_id, a.notes = "", ""
    r = Replayer(a)
    items = json.load(open(r.root / "corpus" / "replay_items.json"))[: a.limit or None]
    extra = json.loads(a.tool_args)
    stats = collections.Counter()
    reasons = collections.Counter()
    t0 = time.time()
    log_p = r.results / f"{a.system}_replay_log.jsonl"
    for idx, it in enumerate(items):
        t1 = time.time()
        if it["type"] == "note":
            texts = [it["content"]]
            m, p = r.manager(f"r5-note-{idx:04d}")
        else:
            sid = f"r5-{it['type']}-{idx:04d}"
            m, p = r.manager(sid, it.get("title", ""))
            texts = [f"{common.USER_LABEL}: {t['user']}\n\nHermes: {t['assistant']}" for t in it["turns"]]
        for text in texts:
            for piece in pieces(text, a.max_chars):
                out = m.handle_tool_call(a.tool, {**extra, a.arg: piece})
                stats["calls"] += 1
                try:
                    j = json.loads(out)
                except Exception:
                    j = {"error": out[:200]}
                if isinstance(j, dict) and j.get("error"):
                    stats["refused"] += 1
                    reasons[str(j["error"])[:60]] += 1
                else:
                    stats["stored"] += 1
        m.flush_pending(timeout=a.turn_timeout)
        _drain_provider_threads(p, a.turn_timeout)
        m.shutdown_all()
        with open(log_p, "a") as f:
            f.write(json.dumps({"idx": idx, "type": it["type"], "secs": round(time.time() - t1, 2)}) + "\n")
        if idx % 25 == 0:
            print(f"[{idx}/{len(items)}] {dict(stats)}", flush=True)
    rep = {"wall_secs": round(time.time() - t0, 1), "max_chars": a.max_chars, **stats,
           "refusal_reasons": dict(reasons.most_common(30))}
    json.dump(rep, open(r.results / f"{a.system}_store_ingest.json", "w"), indent=1)
    print(json.dumps(rep, indent=1))


if __name__ == "__main__":
    os.environ.setdefault("BAKEOFF_DIR", str(Path("bakeoff-run").resolve()))
    main()
