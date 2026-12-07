"""Hermes' built-in ``session_search`` tool (FTS5 over the session store) as a bake-off retriever.

  HERMES_HOME=<empty throwaway dir> HERMES_AGENT_DIR=<hermes-agent checkout> \
    python -m bakeoff.adapters.hermes_session_search ingest <system> [--real]
  HERMES_HOME=... python -m bakeoff.adapters.hermes_session_search ask <system> [--limit N] [--detail adaptive|full]

Ingest writes the corpus into a fresh Hermes state DB under HERMES_HOME through Hermes' own persistence API
(never point HERMES_HOME at a live profile). Episodes that belong to the same session are merged back into one
session; each "[date] Speaker:" turn becomes one message (the user -> user, Hermes -> assistant, the Kanban
dispatcher's task prompt -> user). Knowledge notes become one-message sessions.

  default     every corpus item is searchable (source "cli"), so the tool sees the same input as every other system.
  --real      store items the way a real Hermes install does: Kanban worker sessions get source "kanban", which
              session_search hides, and knowledge notes are left out (they are not in a Hermes session store).

Ask calls ``tools.session_search_tool.session_search(query=...)`` directly, the function the agent's tool call runs.
The query is the question's keywords (the same keyword extractor the vault baseline uses), as an agent would write
it; the tool ANDs the terms and falls back to any-term OR on zero rows by itself. Its JSON result is the context
handed to the shared Haiku reader. One call per question: no follow-up scroll calls.
"""
from __future__ import annotations

import collections
import json
import os
import re
import sys
import time

from .. import common

HERMES_AGENT_DIR = os.environ.get("HERMES_AGENT_DIR", os.path.expanduser("~/.hermes/hermes-agent"))


def _hermes():
    home = os.environ.get("HERMES_HOME", "")
    if not home or os.path.realpath(home) == os.path.realpath(os.path.expanduser("~/.hermes")):
        sys.exit("set HERMES_HOME to an empty throwaway directory, never the live profile")
    if HERMES_AGENT_DIR not in sys.path:
        sys.path.insert(0, HERMES_AGENT_DIR)
    return home


def _turns(ep: dict) -> list[dict]:
    """Split an episode's text into messages on the '[date] Speaker:' headers build_corpus writes."""
    text = ep["text"]
    rx = common.speaker_re()
    marks = list(rx.finditer(text))
    if not marks:  # a knowledge note: one message
        return [{"role": "assistant", "content": text.strip(), "ts": ep["ts"]}]
    out = []
    head = text[:marks[0].start()].strip()
    for i, m in enumerate(marks):
        body = text[m.end(): marks[i + 1].start() if i + 1 < len(marks) else len(text)].strip()
        if i == 0 and head:
            body = head + "\n" + body
        who = m.group(2)
        role = "assistant" if who == "Hermes" else "user"
        try:
            ts = time.mktime(time.strptime(m.group(1), "%Y-%m-%d %H:%M"))
        except ValueError:
            ts = ep["ts"]
        out.append({"role": role, "content": body, "ts": ts})
    return out


def ingest(system: str, real: bool) -> None:
    home = _hermes()
    from persistence.conversation.messages import NewMessage
    from persistence.conversation.sessions import NewSession
    from persistence_assembly import open_persistence, profile_scope

    log = common.IngestLog(system)
    p = open_persistence(profile_scope(home=home), eager=True)
    groups: dict[str, list[dict]] = collections.OrderedDict()
    for ep in common.episodes():  # oldest first
        groups.setdefault(ep["doc"], []).append(ep)
    skipped = collections.Counter()
    for i, (doc, eps) in enumerate(groups.items()):
        t = time.time()
        kind = eps[0]["kind"]
        if real and kind == "note":
            skipped["note"] += len(eps)
            continue
        source = "kanban" if (real and kind == "kanban") else "cli"
        sid = "bk_" + re.sub(r"[^A-Za-z0-9]+", "_", doc)[-60:] + f"_{i}"
        p.sessions.create(NewSession(session_id=sid, source=source, model="bakeoff"))
        p.sessions.set_title(sid, (eps[0].get("title") or doc)[:90] + f" #{i}")
        for ep in eps:
            for m in _turns(ep):
                p.messages.append(sid, NewMessage.from_live({"role": m["role"], "content": m["content"],
                                                              "timestamp": m["ts"]}))
        p.sessions.end(sid, "user_exit")
        for ep in eps:
            log.add(ep["n"], (time.time() - t) / len(eps))
    p.close()
    log.save(config={"real": real, "sessions": len(groups), "skipped": dict(skipped), "llm": None})
    print(system, "ingested", len(log.items), "episodes into", len(groups) - (skipped["note"] and 0), "sessions",
          dict(skipped))


def ask(system: str, limit: int, detail: str) -> None:
    _hermes()
    from tools.session_search_tool import session_search
    from vault_memory.index import keywords

    from ..run_baselines import STOP

    from ..parallel import ask_all

    def recall(question: str):
        query = " ".join(keywords(question, STOP))
        raw = session_search(query=query, limit=limit, detail=detail)
        try:
            d = json.loads(raw)
            meta = {"query": query, "count": d.get("count", 0), "relaxed_from": d.get("relaxed_from")}
        except ValueError:
            meta = {"query": query, "count": None}
        return raw, meta

    ask_all(system, recall)


if __name__ == "__main__":
    cmd, system, *rest = sys.argv[1:]
    if cmd == "ingest":
        ingest(system, "--real" in rest)
    else:
        lim = int(rest[rest.index("--limit") + 1]) if "--limit" in rest else 3
        det = rest[rest.index("--detail") + 1] if "--detail" in rest else "adaptive"
        ask(system, lim, det)
