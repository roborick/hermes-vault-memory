"""Limbic (dyiapanis/limbic 0.9.12 @ dd83d30) adapter for the memory bake-off.

Usage: LIMBIC_SRC=<limbic checkout> python -m bakeoff.adapters.limbic smoke|ingest|ask  [auto|remember]

Limbic is a Hermes MemoryProvider: local ONNX embeddings + NLI, SQLite, no LLM.
It is NOT installed into live Hermes: the plugin package is imported from
$LIMBIC_SRC (as package `limbic`) and the Hermes ABC from $HERMES_AGENT_DIR
(read-only sys.path entries). HERMES_HOME and the model cache are isolated under
$BAKEOFF_DIR/data/limbic.

Variants
  auto     -> system 'limbic'          : the only automatic write path Limbic has.
              sync_turn() and on_session_end() are no-ops; on_pre_compress(messages)
              stores <=3 user messages per call via remember(). We fire it once per
              episode with the episode's turns as messages (generous: real Hermes
              only fires it on context compression).
  remember -> system 'limbic-remember' : the explicit `remember` tool (what the agent
              is instructed to call) on paragraph chunks of every episode.
"""
import collections
import json
import logging
import os
import re
import subprocess
import sys
import threading
import time
from datetime import UTC, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent))
from bakeoff import common  # noqa: E402

DATA = common.DATA / "limbic"
CACHE = DATA / "cache"
HOMES = {"auto": DATA / "hermes_home", "remember": DATA / "hermes_home_remember",
         "smoke_auto": DATA / "smoke_home_auto", "smoke_remember": DATA / "smoke_home_remember"}
SYSTEM = {"auto": "limbic", "remember": "limbic-remember"}
USER = "user"

sys.path.insert(1, os.environ.get("LIMBIC_SRC", str(common.ROOT / "src")))  # package `limbic` (source checkout)
sys.path.insert(2, os.path.expanduser(os.environ.get("HERMES_AGENT_DIR", "~/.hermes/hermes-agent")))  # agent.memory_provider (read-only)
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")

# ---- corpus-time clock (created_at follows episode ts) ----
_CLOCK = {"ts": None}


def _fake_now_iso():
    if _CLOCK["ts"] is None:
        return datetime.now(UTC).isoformat()
    return datetime.fromtimestamp(_CLOCK["ts"], UTC).isoformat()


def make_provider(home: Path):
    home.mkdir(parents=True, exist_ok=True)
    CACHE.mkdir(parents=True, exist_ok=True)
    (home / "limbic.yaml").write_text(
        "embedding:\n  provider: local\n  model: Snowflake/snowflake-arctic-embed-l-v2.0\n  dims: 1024\n"
        f"  cache_dir: {CACHE / 'embedding'}\n"
        "nli:\n  model: MoritzLaurer/multilingual-MiniLMv2-L6-mnli-xnli\n"
        f"  cache_dir: {CACHE / 'nli'}\n")
    os.environ["HERMES_HOME"] = str(home)
    import limbic.provider as P
    import limbic.store_sqlite as S
    P._now_iso = _fake_now_iso
    S._now_iso = _fake_now_iso
    p = P.LimbicMemoryProvider()
    p.initialize("bakeoff-session", hermes_home=str(home), user_id=USER, platform="cli")
    assert p._initialised, "limbic failed to initialise"
    return p


TURN_RE = re.compile(r"^\[(\d{4}-\d\d-\d\d \d\d:\d\d)\] ([A-Za-z ]{1,20}):", re.M)


def episode_messages(ep):
    """Split a flattened transcript back into role messages (the user=user, else assistant)."""
    text = ep["text"]
    ms = list(TURN_RE.finditer(text))
    out = []
    for i, m in enumerate(ms):
        body = text[m.end(): ms[i + 1].start() if i + 1 < len(ms) else len(text)].strip()
        out.append({"role": "user" if m.group(2) in (common.USER_LABEL, "Kanban dispatcher") else "assistant",
                    "content": body})
    if not ms:  # notes have no speaker turns: treat as one user message (the user pasting the note)
        out.append({"role": "user", "content": text})
    return out


def chunks(ep, target=600, hard=1200):
    """Paragraph chunks (blank-line split), merged up to ~target chars, long ones cut at sentences."""
    paras = [p.strip() for p in re.split(r"\n\s*\n", ep["text"]) if p.strip()]
    pieces = []
    for p in paras:
        if len(p) <= hard:
            pieces.append(p)
            continue
        cur = ""
        for s in re.split(r"(?<=[.!?])\s+|\n", p):
            if cur and len(cur) + len(s) > target:
                pieces.append(cur.strip()); cur = ""
            cur += s + " "
            while len(cur) > hard:
                pieces.append(cur[:hard]); cur = cur[hard:]
        if cur.strip():
            pieces.append(cur.strip())
    out, cur = [], ""
    for p in pieces:
        if cur and len(cur) + len(p) > target:
            out.append(cur); cur = ""
        cur = (cur + "\n\n" + p) if cur else p
    if cur:
        out.append(cur)
    head = f"[{ep['date']}] "
    return [head + c for c in out]


def du(path):
    return int(subprocess.check_output(["du", "-sk", str(path)]).split()[0]) * 1024 if Path(path).exists() else 0


def rss_now():
    return int(subprocess.check_output(["ps", "-o", "rss=", "-p", str(os.getpid())]).strip()) * 1024


def fact_count(p):
    try:
        return p.stats(USER).get("total_facts")
    except Exception as e:
        return repr(e)


def ingest(variant, home, log_name, limit=None):
    p = make_provider(home)
    log = common.IngestLog(log_name)
    status = collections.Counter()
    t_all = time.time()
    for i, ep in enumerate(common.episodes()):
        if limit is not None and i >= limit:
            break
        _CLOCK["ts"] = ep["ts"]
        t = time.time()
        st = collections.Counter()
        try:
            if variant == "auto":
                before = p._storage.count(USER)
                p.on_pre_compress(episode_messages(ep))
                st["stored_delta"] += p._storage.count(USER) - before
            else:
                for c in chunks(ep):
                    r = json.loads(p.handle_tool_call("remember", {"content": c}, session_id="bakeoff-session"))
                    st[r.get("status") or ("error" if "error" in r else "?")] += 1
            log.add(ep["n"], time.time() - t, ok=True)
        except Exception as e:
            log.add(ep["n"], time.time() - t, ok=False, err=repr(e)[:300])
        status.update(st)
        print(f"[{i}] n={ep['n']} {ep['kind']} {ep['date']} {time.time()-t:.1f}s {dict(st)}", flush=True)
        if i % 10 == 0:
            log.save(status=dict(status), partial=True)
    _CLOCK["ts"] = None
    refused = sum(v for k, v in status.items() if k.startswith("rejected"))
    n_facts = fact_count(p)
    log.save(status=dict(status), refused_admission=refused, facts_stored=n_facts, partial=False,
             wall_secs=round(time.time() - t_all, 1), db_bytes=du(home), cache_bytes=du(CACHE),
             maxrss_bytes=__import__("resource").getrusage(__import__("resource").RUSAGE_SELF).ru_maxrss,
             config={"embedder": "Snowflake/snowflake-arctic-embed-l-v2.0 int8 ONNX (1024d)",
                     "nli": "MoritzLaurer/multilingual-MiniLMv2-L6-mnli-xnli ONNX",
                     "variant": variant, "created_at": "monkeypatched to episode ts"})
    print("DONE", dict(status), "facts", n_facts, flush=True)
    p.shutdown()


def ask(variant, home, system, qs=None):
    p = make_provider(home)
    time.sleep(3)  # let warm-up thread finish
    ans = common.RESULTS / f"{system}_answers.jsonl"
    if ans.exists():
        ans.unlink()
    qs = qs if qs is not None else common.questions()
    rss, abst, ok = [], 0, 0
    stop = threading.Event()
    peak = [0]

    def sampler():
        while not stop.is_set():
            peak[0] = max(peak[0], rss_now()); time.sleep(0.5)
    threading.Thread(target=sampler, daemon=True).start()
    for q in qs:
        t = time.time()
        ctx = p.prefetch(q["question"], session_id="")
        recall = time.time() - t
        rs = p.recall_status()
        rs = None if rs is None else {"count": rs.count, "label": rs.provider_label}
        native = None
        if not ctx:  # recall_status() is permanently None in 0.9.12; empty prefetch == abstain
            abst += 1
            native = "[limbic abstained: prefetch recalled 0 facts]"
        rss.append(rss_now())
        rec = common.answer_with_reader(system, q, ctx, recall, native_answer=native)
        ok += 1
        print(f"{q['id']} recall={recall:.2f}s ctx={len(ctx)}ch abstain={native is not None} status={str(rs)[:80]} -> {rec['answer'][:100]!r}", flush=True)
    stop.set()
    fp = {"system": system, "answered": ok, "of": len(qs), "abstained": abst,
          "rss_peak_during_ask_bytes": max(peak[0], max(rss)), "rss_mean_bytes": int(sum(rss) / len(rss)),
          "db_bytes": du(home), "model_cache_bytes": du(CACHE), "data_limbic_total_bytes": du(DATA)}
    json.dump(fp, open(common.RESULTS / f"{system}_footprint.json", "w"), indent=1)
    print(fp)
    p.shutdown()


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    mode, variant = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else "auto")
    if mode == "smoke":
        home = HOMES["smoke_" + variant]
        ingest(variant, home, f"limbic_smoke_{variant}", limit=3)
        q = common.questions()[:1]
        ask(variant, home, f"limbic_smoke_{variant}", qs=q)
    elif mode == "ingest":
        ingest(variant, HOMES[variant], SYSTEM[variant])
    elif mode == "ask":
        ask(variant, HOMES[variant], SYSTEM[variant])
