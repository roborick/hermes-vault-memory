"""Feed the bake-off corpus into a MemBukkit store, oldest first, one `add` per session or note.

    membukkit_ingest.py <store> <llm-spec> <replay_items.json> <log.jsonl> [--prewarm N]

Each item is exactly what the MCP tool memory_add does (mcp_server.memory_add: open_store -> Memory.wrap ->
mem.add(text, subject="", date=...) -> local.save_backend; update_meta(bucket_labels={}) when facts were stored),
except a chat/Kanban session is passed as its list of user/assistant messages (Memory.add accepts a message list as one
session) instead of one flattened string, so the distiller sees a real multi-turn session: one LLM call per session.
Notes go in as a single string, as memory_add would send them. Dates are the original item dates.

--prewarm N: fill the distiller's in-memory cache with N parallel workers first, using the identical prompt, key and
mode that ingest computes (same build_transcript / make_key / format_prompt_date). The sequential ingest then hits the
cache, so supersession still runs oldest first. The distiller's call counter is reported for both phases.
"""
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from membukkit.cli.common import open_store
from membukkit.extraction.distiller import build_transcript, make_key
from membukkit.memory_api import Memory, _as_sessions
from membukkit.time_utils import format_prompt_date, parse_datetime

store, llm, items_p, log_p = sys.argv[1:5]
prewarm = int(sys.argv[sys.argv.index("--prewarm") + 1]) if "--prewarm" in sys.argv else 0
items = json.load(open(items_p))


def content(it):
    if it["type"] == "note":
        return it["content"]
    msgs = []
    for t in it["turns"]:
        msgs.append({"role": "user", "content": t["user"]})
        msgs.append({"role": "assistant", "content": t["assistant"]})
    return msgs


t0 = time.time()
sysm, local = open_store(store, llm=llm, create=True)
mem = Memory.wrap(sysm)
dist = sysm._distiller
print(f"opened store in {time.time() - t0:.1f}s; facts={sysm.backend.count()}", flush=True)

done = 0
try:
    done = sum(1 for _ in open(log_p))
except FileNotFoundError:
    pass

if prewarm and done == 0:
    tw = time.time()

    def warm(it):
        sess = _as_sessions(content(it))[0]
        turns = [(m.get("role", "user"), m.get("content", "")) for m in sess]
        transcript = build_transcript(turns, numbered=True)
        date_str = format_prompt_date(parse_datetime(it["date"]))
        doc_mode = not any(r == "assistant" for r, _ in turns)  # doc_type="chat" is truthy in Memory.add
        key = make_key("ingest", 0, transcript)
        for attempt in range(3):
            try:
                return len(dist.distill(key, transcript, date_str, mode="document" if doc_mode else "chat"))
            except Exception as e:  # noqa: BLE001
                print("prewarm retry", attempt, str(e)[:120], flush=True)
                time.sleep(10)
        return -1

    with ThreadPoolExecutor(prewarm) as ex:
        n = list(ex.map(warm, items))
    print(f"prewarm: {len(n)} sessions, distiller LLM calls={dist._calls}, failed={sum(x < 0 for x in n)}, "
          f"facts={sum(x for x in n if x > 0)}, {time.time() - tw:.0f}s", flush=True)
    json.dump({"prewarm_calls": dist._calls, "prewarm_secs": round(time.time() - tw, 1),
               "prewarm_failed": sum(x < 0 for x in n), "prewarm_facts": sum(x for x in n if x > 0)},
              open(log_p.replace(".jsonl", "_prewarm.json"), "w"))

calls_before = dist._calls
for idx in range(done, len(items)):
    it = items[idx]
    t = time.time()
    rep = mem.add(content(it), subject="", date=it["date"])
    local.save_backend(mem.backend)
    if rep.n_stored:
        local.update_meta(bucket_labels={})
    d = rep.to_dict()
    with open(log_p, "a") as f:
        f.write(json.dumps({"idx": idx, "type": it["type"], "date": it["date"], "secs": round(time.time() - t, 3),
                            "n_stored": d.get("n_stored"), "superseded": len(d.get("superseded") or []),
                            "status": d.get("status"), "warnings": d.get("warnings"),
                            "n_facts": mem.backend.count()}) + "\n")
    if idx % 20 == 0:
        print(f"[{idx}/{len(items)}] facts={mem.backend.count()} {time.time() - t0:.0f}s", flush=True)
print(json.dumps({"ingest_distiller_calls_after_prewarm": dist._calls - calls_before, "total_distiller_calls":
                  dist._calls, "facts": mem.backend.count(), "wall_secs": round(time.time() - t0, 1)}), flush=True)
