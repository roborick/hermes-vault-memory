"""Round 3: replay the history turn by turn into a Hermes session store (state.db), the way Hermes persists a live
chat, then feed the tool-style systems that read that store.

  python -m bakeoff.replay_store ingest --home <isolated HERMES_HOME> [--real] [--vault]
  python -m bakeoff.replay_store ask --home <home> --system <name> --tool session_search|vault_search [...]

Ingest, per session (oldest first): sessions.create -> for every turn messages.append(user) then
messages.append(assistant) (with the turn's own timestamp) -> sessions.end("user_exit"). With --vault, the
vault-memory exporter then runs exactly as the plugin's on_session_finalize hook runs it (one incremental export,
which also refreshes the vault's FTS index), with "now" set to the session's last message + the plugin's quiet
period, so the historical session counts as finished.

  default  every item is searchable (source "cli"); old memory-tool notes are one-message sessions, so the tool sees
           the same input as every other system.
  --real   what a real install holds: Kanban worker sessions get source "kanban" (session_search hides them; the
           vault exports them), and the notes are absent (they lived in the old memory tool, not in sessions).

Ask: one call of the tool the agent would make, per question, then the shared Haiku reader.
  session_search: query = the question's keywords (as round 2), --limit / --detail as round 2.
  vault_search:   the plugin's own handler with the question as the query and its defaults (6 notes, 2,500 chars).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path


def _ts(stamp: str) -> float:
    return time.mktime(time.strptime(stamp, "%Y-%m-%d %H:%M"))


STAMP = re.compile(r"^\[(\d{4}-\d\d-\d\d \d\d:\d\d)\] ")


def ingest(a):
    from persistence.conversation.messages import NewMessage
    from persistence.conversation.sessions import NewSession
    from persistence_assembly import open_persistence, profile_scope

    root = Path(os.environ["BAKEOFF_DIR"])
    items = json.load(open(root / "corpus" / "replay_items.json"))
    p = open_persistence(profile_scope(home=a.home), eager=True)
    exporter = None
    if a.vault:
        from vault_memory import config as vcfg
        from vault_memory import exporter as vexp

        st = vcfg.load()
        exporter = (vexp, st)
    counts = {"sessions": 0, "messages": 0, "exports": 0, "skipped_notes": 0}
    t0 = time.time()
    for idx, it in enumerate(items):
        if it["type"] == "note":
            if a.real:
                counts["skipped_notes"] += 1
                continue
            turns = [{"user": None, "assistant": it["content"]}]
        else:
            turns = it["turns"]
        source = "kanban" if (a.real and it["type"] == "kanban") else "cli"
        sid = f"r3_{it['type']}_{idx:04d}"
        p.sessions.create(NewSession(session_id=sid, source=source, model="bakeoff"))
        title = (it.get("title") or it.get("doc") or sid)[:90]
        p.sessions.set_title(sid, f"{title} #{idx}")
        last = it["ts"]
        for t in turns:
            for role in ("user", "assistant"):
                c = t[role]
                if c is None:
                    continue
                m = STAMP.match(c)
                ts = _ts(m.group(1)) if m else last
                last = max(last, ts)
                p.messages.append(sid, NewMessage.from_live({"role": role, "content": c, "timestamp": ts}))
                counts["messages"] += 1
        p.sessions.end(sid, "user_exit")
        # Replay clock: give the session the wall-clock times it had when it really happened (a live install
        # stamps started_at/ended_at with "now"; the store API has no way to pass them in).
        import sqlite3

        with sqlite3.connect(Path(a.home) / "state.db") as db:
            db.execute("UPDATE sessions SET started_at=?, ended_at=?, last_activity_at=? WHERE id=?",
                       (it["ts"], last, last, sid))
        counts["sessions"] += 1
        if exporter:
            vexp, st = exporter
            vexp.export(st, days=3650, now=last + st.quiet_minutes * 60 + 1)
            counts["exports"] += 1
        if idx % 25 == 0:
            print(idx, counts, flush=True)
    p.close()
    counts["wall_secs"] = round(time.time() - t0, 1)
    out = root / "results" / f"store_{'real' if a.real else 'full'}_ingest.json"
    json.dump(counts, open(out, "w"), indent=1)
    print(counts)


def ask(a):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from bakeoff import common

    qs = common.questions()
    ap = common.RESULTS / f"{a.system}_answers.jsonl"
    done = {json.loads(line)["qid"] for line in open(ap)} if ap.exists() else set()
    if a.tool == "session_search":
        from tools.session_search_tool import session_search

        from bakeoff.run_baselines import STOP
        from vault_memory.index import keywords

        def call(q):
            return session_search(query=" ".join(keywords(q, STOP)), limit=a.limit, detail=a.detail)
    else:
        import importlib
        import tempfile

        # Import the repo root as the plugin package, the way Hermes loads it from plugins/vault-memory/.
        shim = Path(tempfile.mkdtemp(prefix="vmplug-"))
        (shim / "vault_memory_plugin").symlink_to(Path(__file__).resolve().parent.parent)
        sys.path.insert(0, str(shim))
        plug = importlib.import_module("vault_memory_plugin")

        def call(q):
            return plug.handle_search({"query": q})
    for q in qs:
        if q["id"] in done:
            continue
        t = time.time()
        ctx = call(q["question"])
        common.answer_with_reader(a.system, q, ctx or "(no memory available)", time.time() - t)
        print(q["id"], len(ctx or ""), flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("phase", choices=["ingest", "ask"])
    ap.add_argument("--home", required=True)
    ap.add_argument("--real", action="store_true")
    ap.add_argument("--vault", action="store_true")
    ap.add_argument("--system", default="")
    ap.add_argument("--tool", default="session_search")
    ap.add_argument("--limit", type=int, default=3)
    ap.add_argument("--detail", default="adaptive")
    a = ap.parse_args()
    os.environ["HERMES_HOME"] = a.home
    for k in list(os.environ):
        if k.startswith("HERMES_KANBAN"):
            del os.environ[k]
    if os.path.realpath(a.home) == os.path.realpath(os.path.expanduser("~/.hermes")):
        sys.exit("never the live profile")
    ingest(a) if a.phase == "ingest" else ask(a)


if __name__ == "__main__":
    main()
