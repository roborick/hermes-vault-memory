"""OpenViking (catalog plugin-catalog/openviking.yaml: volcengine/OpenViking @ e855796, examples/hermes-plugin, plugin
2.1.2; server openviking 0.5.8 from PyPI) adapter for the bake-off.

  HERMES_HOME=<isolated home with the plugin installed and linked> \
    python -m bakeoff.adapters.openviking ingest|ask <system>

Run it with a Hermes checkout the plugin can import on PYTHONPATH (see report/ROUND2.md: the pinned plugin needs
agent.message_content, which current Hermes main no longer has, so we used the Hermes commit OpenViking's own CI pins).
The plugin is loaded through Hermes' own loader (plugins.memory.load_memory_provider) and driven the way Hermes drives
a memory provider, per corpus session (episodes of one session merged):

  initialize(session_id, hermes_home, platform="cli", agent_context="primary")
  sync_turn(user, assistant) for every user->assistant pair, oldest first (notes: the note as the user turn)
  on_session_end(messages)  -> commit, which queues server-side memory extraction (LLM)

After all sessions, POST /api/v1/system/wait until the extraction queue drains, so recall sees every memory.
Recall per question, from a fresh session: prefetch(question) (what Hermes injects automatically) + the viking_search
tool result for the question (what the agent gets when it calls the tool). Both go to the shared Haiku reader.
"""
from __future__ import annotations

import collections
import json
import os
import re
import subprocess
import sys
import time

from .. import common

TURN_RE = re.compile(r"^\[(\d{4}-\d\d-\d\d \d\d:\d\d)\] ([A-Za-z ]{1,20}):", re.M)


def episode_messages(ep):
    text = ep["text"]
    ms = list(TURN_RE.finditer(text))
    out = []
    for i, m in enumerate(ms):
        body = text[m.end(): ms[i + 1].start() if i + 1 < len(ms) else len(text)].strip()
        out.append({"role": "user" if m.group(2) in (common.USER_LABEL, "Kanban dispatcher") else "assistant",
                    "content": body})
    if not ms:
        out.append({"role": "user", "content": text})
    return out


def pairs(messages):
    u, out = [], []
    for m in messages:
        if m["role"] == "user":
            u.append(m["content"])
        else:
            out.append(("\n\n".join(u), m["content"]))
            u = []
    if u:
        out.append(("\n\n".join(u), ""))
    return out


def provider(session_id):
    from plugins.memory import load_memory_provider

    p = load_memory_provider("openviking")
    if p is None:
        sys.exit("OpenViking provider failed to load (see warning above)")
    p.initialize(session_id, hermes_home=os.environ["HERMES_HOME"], platform="cli", agent_context="primary")
    if not p._client:
        sys.exit("OpenViking provider has no healthy client")
    return p


def wait_queue(p, timeout=7200):
    t = time.time()
    while time.time() - t < timeout:
        try:
            r = p._client.post("/api/v1/system/wait", {"timeout": 600})
            res = r.get("result") if isinstance(r, dict) else None
            print("wait:", json.dumps(res)[:300], flush=True)
            if not isinstance(res, dict) or res.get("timeout") is not True:
                return time.time() - t
        except Exception as e:  # noqa: BLE001
            print("wait error:", repr(e)[:200], flush=True)
            time.sleep(30)
    return time.time() - t


def du(path):
    return int(subprocess.check_output(["du", "-sk", str(path)]).split()[0]) * 1024 if os.path.exists(path) else 0


def ingest(system, limit=None):
    log = common.IngestLog(system)
    groups = collections.OrderedDict()
    for ep in common.episodes():
        groups.setdefault(ep["doc"], []).append(ep)
    items = list(groups.items())[:limit] if limit else list(groups.items())
    n_turns = 0
    p = None
    for i, (doc, eps) in enumerate(items):
        t = time.time()
        sid = f"bk-{i:04d}"
        p = provider(sid)
        msgs = [m for ep in eps for m in episode_messages(ep)]
        err = None
        try:
            for u, a in pairs(msgs):
                p.sync_turn(u, a, session_id=sid)
                n_turns += 1
            p.on_session_end(msgs)
        except Exception as e:  # noqa: BLE001
            err = repr(e)
        finally:
            if i < len(items) - 1:
                p.shutdown()
        for ep in eps:
            log.add(ep["n"], (time.time() - t) / len(eps), ok=err is None, err=err)
        print(f"[{i}] {doc[:40]} eps={len(eps)} {time.time() - t:.1f}s {err or ''}", flush=True)
        if i % 20 == 0:
            log.save(partial=True)
    t_wait = wait_queue(p)
    p.shutdown()
    log.save(partial=False, sessions=len(items), turns=n_turns, queue_drain_secs=round(t_wait, 1),
             store_bytes=du(os.path.join(os.environ["HERMES_HOME"], "openviking", "data")),
             config={"mode": "custom server on 127.0.0.1 with Quick Local's generated ov.conf",
                     "embedding": "local bge-small-zh-v1.5-f16", "recall_scope": "peer"})


def ask(system):
    from ..parallel import ask_all

    p = provider("bakeoff-ask")

    def recall(question):
        pre = p.prefetch(question, session_id="bakeoff-ask")
        tool = p.handle_tool_call("viking_search", {"query": question})
        return f"{pre}\n\n## viking_search\n{tool}", {"prefetch_chars": len(pre), "tool_chars": len(tool)}

    ask_all(system, recall)
    p.shutdown()


if __name__ == "__main__":
    cmd, system, *rest = sys.argv[1:]
    if cmd == "ingest":
        ingest(system, int(rest[rest.index("--limit") + 1]) if "--limit" in rest else None)
    else:
        ask(system)
