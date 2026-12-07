#!/usr/bin/env python3
"""Memanto (moorcheh-ai) adapter for the memory bake-off — fully local on-prem mode.

Stack: docker compose project `bakeoff-memanto` (bakeoff/stacks/memanto/docker-compose.yml):
  bakeoff-memanto-server  (moorcheh/server, http://127.0.0.1:8080; embeddings via Ollama, LLM via BAKEOFF_LLM_BASE_URL)
  bakeoff-memanto-ollama  (ollama/ollama, nomic-embed-text only)
Memanto client state is isolated under $BAKEOFF_DIR/data/memanto/home/.memanto (HOME is overridden for this process).

Run with:  python -m bakeoff.adapters.memanto {ingest,ask,footprint} ...   (pip install memanto)
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
from bakeoff import common  # noqa: E402

DATA = common.DATA / "memanto"
MEMANTO_HOME = DATA / "home"
SERVER_URL = "http://127.0.0.1:8080"
LLM_MODEL = common.MODEL
EMBED_MODEL = "nomic-embed-text"
MAX_CHARS = 4000  # nomic-embed-text in Ollama rejects >2048 tokens (server does not truncate; failure is async
                  # and silent). Memanto itself caps content at 10000 chars (InputLimits.MAX_TEXT_LENGTH).
RECALL_K = 15
TYPE_BY_KIND = {"chat": "event", "kanban": "artifact", "note": "fact"}


def _bootstrap() -> None:
    """Point Memanto at the local on-prem server before it is imported."""
    cfg = MEMANTO_HOME / ".memanto"
    (cfg / "on-prem").mkdir(parents=True, exist_ok=True)
    (cfg / "config.yaml").write_text("backend: on-prem\n")
    state = cfg / "on-prem" / "state.json"
    st = json.loads(state.read_text()) if state.exists() else {}
    st.update(url=SERVER_URL, embedding_provider="ollama", embedding_model=EMBED_MODEL,
              llm_provider="openai", llm_model=LLM_MODEL)
    state.write_text(json.dumps(st, indent=2))
    os.environ.setdefault("BAKEOFF_REAL_HOME", os.environ.get("HOME", ""))
    os.environ["HOME"] = str(MEMANTO_HOME)
    os.environ["MEMANTO_BACKEND"] = "on-prem"
    os.environ["MOORCHEH_ONPREM_URL"] = SERVER_URL
    os.environ.pop("MOORCHEH_API_KEY", None)


_bootstrap()
from memanto.app.core import MemoryRecord  # noqa: E402
from memanto.cli.client.sdk_client import SdkClient  # noqa: E402


def client_for(agent: str) -> SdkClient:
    c = SdkClient("on-prem")  # same placeholder the memanto CLI factory uses for on-prem (no key)
    try:
        c.create_agent(agent, pattern="project", description="memory bake-off")
    except Exception as e:  # already exists
        if "exist" not in str(e).lower():
            raise
    c.activate_agent(agent, duration_hours=72)
    return c


def split(text: str, limit: int = MAX_CHARS) -> list[str]:
    if len(text) <= limit:
        return [text]
    parts, cur = [], ""
    for para in text.split("\n"):
        while len(para) > limit:
            parts.append(para[:limit]); para = para[limit:]
        if len(cur) + len(para) + 1 > limit:
            parts.append(cur); cur = ""
        cur = f"{cur}\n{para}" if cur else para
    if cur:
        parts.append(cur)
    return parts


def health() -> dict:
    import httpx
    return httpx.get(f"{SERVER_URL}/health", timeout=10).json()


def cmd_ingest(a) -> None:
    c = client_for(a.agent)
    ws = c._get_write_service()
    log = common.IngestLog("memanto")
    n_split = n_docs = 0
    items_before = health().get("items", 0)
    for i, ep in enumerate(common.episodes()):
        if a.limit and i >= a.limit:
            break
        ts = datetime.fromtimestamp(ep["ts"], tz=UTC)
        chunks = split(ep["text"])
        n_split += len(chunks) > 1
        t0 = time.time()
        err = None
        try:
            for k, chunk in enumerate(chunks):
                suffix = f" (part {k+1}/{len(chunks)})" if len(chunks) > 1 else ""
                title = f"{ep['date']} {ep['title']}"[: 100 - len(suffix)] + suffix
                content = f"Date: {ep['date']} | Source: {ep['kind']} {ep['doc']}\n\n{chunk}"
                # Same path as SdkClient.remember(), but sets created_at to the episode time
                # (the public remember() has no timestamp argument).
                rec = MemoryRecord(type=TYPE_BY_KIND.get(ep["kind"], "fact"), title=title, content=content,
                                   agent_id=a.agent, actor_id=a.agent, confidence=0.9,
                                   tags=[ep["kind"]], source="user", provenance="imported",
                                   created_at=ts, updated_at=ts)
                res = ws.store_memory(rec)
                if not res or not res.get("id"):
                    raise RuntimeError(f"store_memory returned {res!r}")
                n_docs += 1
        except Exception as e:
            err = f"{type(e).__name__}: {e}"[:500]
        secs = time.time() - t0
        log.add(ep["n"], secs, ok=err is None, err=err)
        print(f"ep {ep['n']:>4} {ep['kind']:<6} chunks={len(chunks)} {secs:6.2f}s {'OK' if not err else err}", flush=True)
    # on-prem upload is accepted immediately and embedded asynchronously; failed embeddings are
    # dropped silently, so wait for the server item count to reach the expected total.
    expected = items_before + n_docs
    t0, last, stable = time.time(), -1, 0
    while time.time() - t0 < 1800:
        items = health().get("items", 0)
        if items >= expected:
            last = items
            break
        stable = stable + 1 if items == last else 0
        if stable >= 20:  # no progress for ~60s
            break
        last = items
        time.sleep(3)
    index_secs = time.time() - t0
    print(f"docs uploaded={n_docs} server items {items_before}->{last} expected {expected} "
          f"(async indexing wait {index_secs:.0f}s){'' if last >= expected else '  WARNING: missing docs'}")
    log.save(agent=a.agent, server_url=SERVER_URL, embedding=f"ollama/{EMBED_MODEL}",
             episodes_split=n_split, docs_uploaded=n_docs, max_chars=MAX_CHARS,
             server_items_before=items_before, server_items_after=last,
             async_index_wait_secs=round(index_secs, 1))


def fmt_memory(m: dict) -> str:
    title = m.get("title") or ""
    body = m.get("content") or m.get("text") or ""
    date = m.get("created_at") or ""
    score = m.get("similarity_score", m.get("score", ""))
    return f"[{date} score={score}] {title}\n{body}"


SMOKE_QUESTIONS = [
    {"id": "smoke1", "question": "What was the advisor plugin contextvar fix about?"},
    {"id": "smoke2", "question": "What happened in the first week of November 2026?"},
]


def cmd_ask(a) -> None:
    c = client_for(a.agent)
    qs = SMOKE_QUESTIONS if a.smoke else common.questions()
    for q in qs:
        t0 = time.time()
        r = c.recall(a.agent, q["question"], limit=RECALL_K, status="all")
        recall_secs = time.time() - t0
        mems = r.get("memories", [])
        context = "\n\n---\n\n".join(fmt_memory(m) for m in mems)
        native = None
        try:
            ans = c.answer(a.agent, q["question"], limit=RECALL_K, ai_model=LLM_MODEL, temperature=0.0)
            native = ans.get("answer")
        except Exception as e:
            native = f"ERROR {type(e).__name__}: {e}"[:500]
        rec = common.answer_with_reader("memanto", q, context, recall_secs, native_answer=native)
        print(json.dumps({"id": q["id"], "recall_secs": round(recall_secs, 3), "n_memories": len(mems),
                          "native_answer": native, "reader": rec if not isinstance(rec, dict) else
                          {k: rec[k] for k in rec if k not in ("context",)}}, default=str)[:3000], flush=True)


def _sh(cmd: list[str]) -> str:
    # docker CLI needs the real HOME (~/.docker -> colima context); HOME is overridden for Memanto
    env = dict(os.environ, HOME=os.environ.get("BAKEOFF_REAL_HOME") or str(Path.home()))
    r = subprocess.run(cmd, capture_output=True, text=True, env=env)
    return r.stdout + (r.stderr if r.returncode else "")


def cmd_footprint(a) -> None:
    print(_sh(["docker", "stats", "--no-stream", "--format",
                          "table {{.Name}}\t{{.MemUsage}}\t{{.CPUPerc}}",
                "bakeoff-memanto-server", "bakeoff-memanto-ollama"]))
    print("docker volumes (data lives in the colima VM, not under $BAKEOFF_DIR/data/memanto):")
    print("\n".join(l for l in _sh(["docker", "system", "df", "-v"]).splitlines()
                    if l.startswith(("VOLUME NAME", "bakeoff-memanto_"))))
    print(_sh(["docker", "image", "ls", "--format", "{{.Repository}}:{{.Tag}} {{.Size}}", "moorcheh/server"]).strip())
    print(_sh(["docker", "image", "ls", "--format", "{{.Repository}}:{{.Tag}} {{.Size}}", "ollama/ollama"]).strip())
    print("client state:", _sh(["du", "-sh", str(MEMANTO_HOME)]).strip())
    try:
        print("server health:", health())
    except Exception as e:
        print("server health error:", e)


def main() -> None:
    p = argparse.ArgumentParser()
    sp = p.add_subparsers(dest="cmd", required=True)
    i = sp.add_parser("ingest"); i.add_argument("--limit", type=int); i.add_argument("--agent", default="bakeoff")
    q = sp.add_parser("ask"); q.add_argument("--agent", default="bakeoff")
    q.add_argument("--smoke", action="store_true", help="use 2 built-in smoke questions (no questions file)")
    sp.add_parser("footprint")
    a = p.parse_args()
    {"ingest": cmd_ingest, "ask": cmd_ask, "footprint": cmd_footprint}[a.cmd](a)


if __name__ == "__main__":
    main()
