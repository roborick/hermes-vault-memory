"""Mnemosyne (catalog plugin-catalog/mnemosyne.yaml: mnemosyne-oss/mnemosyne @ 7106311, catalog wrapper 0.7.7,
which installs mnemosyne-hermes 0.7.7 + mnemosyne-memory[embeddings] 4.0.0 from PyPI) adapter for the bake-off.

  MNEMO_HOME=<empty dir> python -m bakeoff.adapters.mnemosyne ingest|ask <system> [--roles user|user,assistant]

Mnemosyne is a Hermes MemoryProvider: SQLite + sqlite-vec + FTS5, local fastembed embeddings (BAAI/bge-small-en-v1.5
from Hugging Face). It is NOT installed into live Hermes. The provider is imported from its own venv, the Hermes
MemoryProvider ABC from $HERMES_AGENT_DIR (a read-only sys.path entry). HOME and HERMES_HOME are both pointed at
$MNEMO_HOME before import, because the package writes some caches under Path.home()/.hermes.

How Hermes drives it, and how this adapter does the same, per corpus session (episodes of one session merged):
  initialize(session_id, hermes_home, platform="cli", agent_context="primary")
  sync_turn(user, assistant) for every user->assistant pair, oldest first (notes: the note as the user turn)
  on_session_end(messages)   -> its sleep()/consolidation
Recall, per question, from a fresh session:
  context = prefetch(question)  (what Hermes injects automatically each turn)
          + mnemosyne_recall tool result for the question (what the agent gets when it calls the tool)
Both are handed to the shared Haiku reader; the prefetch block alone is also recorded.

Its consolidation LLM is pointed at MNEMOSYNE_LLM_BASE_URL (set it to the same local endpoint as the reader).
Media/modality stays off (MNEMOSYNE_MODALITY_ENABLED=false).
--roles is the plugin's documented sync_roles setting. The shipped default is "user" (assistant turns not saved).
"""
from __future__ import annotations

import collections
import os
import re
import subprocess
import sys
import time

from .. import common

MNEMO_HOME = os.environ.get("MNEMO_HOME", "")
if not MNEMO_HOME:
    sys.exit("set MNEMO_HOME to an empty throwaway directory")
os.environ["HOME"] = MNEMO_HOME
os.environ["HERMES_HOME"] = os.path.join(MNEMO_HOME, ".hermes")
os.environ.setdefault("MNEMOSYNE_MODALITY_ENABLED", "false")
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
os.environ.setdefault("MNEMOSYNE_MODEL_CACHE_DIR", os.path.join(MNEMO_HOME, "models"))
sys.path.append(os.path.expanduser(os.environ.get("HERMES_AGENT_DIR", "~/.hermes/hermes-agent")))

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


def provider(session_id, roles):
    from mnemosyne_hermes import MnemosyneMemoryProvider

    p = MnemosyneMemoryProvider()
    kw = dict(hermes_home=os.environ["HERMES_HOME"], platform="cli", agent_context="primary")
    if roles:
        kw["sync_roles"] = roles
    p.initialize(session_id, **kw)
    return p


def du(path):
    return int(subprocess.check_output(["du", "-sk", str(path)]).split()[0]) * 1024 if os.path.exists(path) else 0


def ingest(system, roles):
    os.makedirs(os.environ["HERMES_HOME"], exist_ok=True)
    log = common.IngestLog(system)
    groups = collections.OrderedDict()
    for ep in common.episodes():
        groups.setdefault(ep["doc"], []).append(ep)
    n_turns = 0
    for i, (doc, eps) in enumerate(groups.items()):
        t = time.time()
        sid = f"bk-{i:04d}"
        p = provider(sid, roles)
        msgs = [m for ep in eps for m in episode_messages(ep)]
        err = None
        try:
            for u, a in pairs(msgs):
                p.sync_turn(u, a, session_id=sid, messages=msgs)
                n_turns += 1
            p.on_session_end(msgs)
        except Exception as e:  # noqa: BLE001
            err = repr(e)
        finally:
            p.shutdown()
        for ep in eps:
            log.add(ep["n"], (time.time() - t) / len(eps), ok=err is None, err=err)
        print(f"[{i}] {doc[:40]} eps={len(eps)} {time.time() - t:.1f}s {err or ''}", flush=True)
        if i % 20 == 0:
            log.save(partial=True)
    log.save(partial=False, sessions=len(groups), turns=n_turns, store_bytes=du(os.environ["HERMES_HOME"]),
             model_cache_bytes=du(os.path.join(MNEMO_HOME, ".cache")),
             maxrss_bytes=__import__("resource").getrusage(__import__("resource").RUSAGE_SELF).ru_maxrss,
             config={"sync_roles": roles or "default (user)", "modality": "off",
                     "llm": os.environ.get("MNEMOSYNE_LLM_BASE_URL", "")})


def ask(system, roles):
    from ..parallel import ask_all

    p = provider("bakeoff-ask", roles)

    def recall(question):
        t = time.time()
        pre = p.prefetch(question, session_id="bakeoff-ask")
        t_pre = time.time() - t
        tool = p.handle_tool_call("mnemosyne_recall", {"query": question})
        return f"{pre}\n\n## mnemosyne_recall\n{tool}", {"prefetch_chars": len(pre), "tool_chars": len(tool),
                                                         "prefetch_secs": round(t_pre, 3)}

    ask_all(system, recall)
    p.shutdown()


if __name__ == "__main__":
    cmd, system, *rest = sys.argv[1:]
    roles = rest[rest.index("--roles") + 1].split(",") if "--roles" in rest else None
    (ingest if cmd == "ingest" else ask)(system, roles)
