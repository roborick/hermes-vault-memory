"""Mem0 OSS (mem0ai, local mode) adapter for the memory bake-off.

Usage:  python -m bakeoff.adapters.mem0 smoke|ingest|ask|count   (pip install mem0ai sentence-transformers)
LLM: BAKEOFF_LLM_BASE_URL (OpenAI-compatible, tag 'mem0'). Embeddings: local sentence-transformers.
Vector store: qdrant local (embedded, on-disk path). History DB: sqlite. Graph store: off.
"""
import collections
import json
import logging
import os
import resource
import subprocess
import sys
import time

from bakeoff import common  # noqa: E402

os.environ["MEM0_TELEMETRY"] = "false"
DATA = common.DATA / "mem0"
os.environ["MEM0_DIR"] = str(DATA / "mem0_home")  # keep ~/.mem0 side files inside the bake-off dir
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
os.environ.pop("OPENAI_API_KEY", None)
os.environ.pop("MEM0_API_KEY", None)
os.environ.pop("OPENROUTER_API_KEY", None)

EMBED_MODEL = "multi-qa-MiniLM-L6-cos-v1"
EMBED_DIMS = 384


def config(name):
    base = DATA / name
    base.mkdir(parents=True, exist_ok=True)
    return {
        "llm": {"provider": "openai", "config": {
            "model": common.MODEL, "api_key": common.llm_key(),
            "openai_base_url": common.llm_base("mem0"),
            "temperature": 0.1, "max_tokens": 4000}},
        "embedder": {"provider": "huggingface", "config": {"model": EMBED_MODEL, "embedding_dims": EMBED_DIMS}},
        "vector_store": {"provider": "qdrant", "config": {
            "collection_name": f"bakeoff_{name}", "path": str(base / "qdrant"),
            "embedding_model_dims": EMBED_DIMS, "on_disk": True}},
        "history_db_path": str(base / "history.db"),
    }


def make_memory(name):
    from mem0 import Memory
    return Memory.from_config(config(name))


def du(path):
    return int(subprocess.check_output(["du", "-sk", str(path)]).split()[0]) * 1024


def rss_now():
    return int(subprocess.check_output(["ps", "-o", "rss=", "-p", str(os.getpid())]).strip()) * 1024


def maxrss():
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss  # bytes on macOS


def episode_messages(ep):
    return [{"role": "user", "content": f"[Date: {ep['date']}]\n{ep['text']}"}]


def add_episode(m, ep, user_id):
    last = None
    for attempt in range(3):
        try:
            return m.add(episode_messages(ep), user_id=user_id, infer=True,
                         metadata={"doc": ep["doc"], "kind": ep["kind"], "date": ep["date"], "n": ep["n"]}), attempt
        except Exception as e:  # transient: retry twice
            last = e
            time.sleep(5 * (attempt + 1))
    raise last


def count_events(res, counter):
    for r in (res or {}).get("results", []):
        counter[r.get("event", "?")] += 1


def ingest(name, user_id, limit=None, log_name="mem0"):
    m = make_memory(name)
    log = common.IngestLog(log_name)
    events = collections.Counter()
    retries = 0
    for i, ep in enumerate(common.episodes()):
        if limit is not None and i >= limit:
            break
        t = time.time()
        try:
            res, att = add_episode(m, ep, user_id)
            retries += att
            count_events(res, events)
            log.add(ep["n"], time.time() - t, ok=True)
            nres = len(res.get("results", []))
        except Exception as e:
            log.add(ep["n"], time.time() - t, ok=False, err=repr(e))
            nres = f"ERR {e!r}"[:200]
        print(f"[{i}] n={ep['n']} {ep['kind']} {ep['date']} {time.time()-t:.1f}s -> {nres}", flush=True)
        if i % 10 == 0:
            log.save(events=dict(events), retries=retries, partial=True)
    allm = m.get_all(filters={"user_id": user_id}, top_k=100000)
    n_mem = len(allm.get("results", allm) if isinstance(allm, dict) else allm)
    log.save(events=dict(events), retries=retries, memories=n_mem, partial=False,
             disk_bytes=du(DATA / name), maxrss_bytes=maxrss(),
             config={"embedder": EMBED_MODEL, "dims": EMBED_DIMS, "vector_store": "qdrant-local(on_disk)",
                     "llm": "openai-compatible endpoint, tag mem0", "graph_store": None})
    print("DONE", dict(events), "memories", n_mem, flush=True)
    return m, user_id


def fmt_ctx(results):
    out = []
    for r in results:
        md = r.get("metadata") or {}
        out.append({"memory": r.get("memory"), "date": md.get("date"), "doc": md.get("doc"), "kind": md.get("kind"),
                    "updated_at": r.get("updated_at"), "created_at": r.get("created_at"),
                    "score": round(r.get("score") or 0, 4)})
    return out


def ask(name="full", user_id="user", system="mem0", qs=None):
    m = make_memory(name)
    p = common.RESULTS / f"{system}_answers.jsonl"
    if p.exists():
        p.unlink()
    qs = qs if qs is not None else common.questions()
    rss = []
    ok = 0
    for q in qs:
        t = time.time()
        res = m.search(q["question"], filters={"user_id": user_id}, top_k=20)
        recall = time.time() - t
        ctx = fmt_ctx(res.get("results", res) if isinstance(res, dict) else res)
        rss.append(rss_now())
        rec = common.answer_with_reader(system, q, ctx, recall)
        ok += 1
        print(f"{q['id']} recall={recall:.2f}s ctx={len(ctx)} -> {rec['answer'][:120]}", flush=True)
    fp = {"system": system, "answered": ok, "of": len(qs), "rss_peak_during_ask_bytes": max(rss),
          "rss_mean_bytes": int(sum(rss) / len(rss)), "maxrss_process_bytes": maxrss(),
          "disk_bytes": du(DATA / name)}
    json.dump(fp, open(common.RESULTS / f"{system}_footprint.json", "w"), indent=1)
    print(fp)


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    mode = sys.argv[1]
    if mode == "smoke":
        m, uid = ingest("smoke", "smoke", limit=3, log_name="mem0_smoke")
        r = m.search("What changed recently?", filters={"user_id": "smoke"}, top_k=5)
        print(json.dumps(r, indent=1, default=str)[:3000])
    elif mode == "ingest":
        ingest("full", "user")
    elif mode == "ask":
        ask()
    elif mode == "count":
        m = make_memory("full")
        a = m.get_all(filters={"user_id": "user"}, top_k=100000)
        print(len(a.get("results", a) if isinstance(a, dict) else a))
