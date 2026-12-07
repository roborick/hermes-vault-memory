#!/usr/bin/env python3
"""Honcho adapter for the memory bake-off.

Stack: bakeoff/stacks/honcho (compose project 'bakeoff-honcho'), API on http://127.0.0.1:8010.
Run with: python -m bakeoff.adapters.honcho <ingest|ask|footprint> ...   (pip install honcho-ai)

Mapping: one Honcho session per ep['doc']; chat/kanban episodes are split into per-speaker
messages ('<BAKEOFF_USER_LABEL>:' / 'Kanban dispatcher:' -> peer 'user', 'Hermes:' -> peer 'hermes');
notes -> one message from 'hermes'. Both peers have observe_me=True: Honcho only derives
memory from messages whose *sender* is observed, and ~44% of episodes (notes) are sent by
'hermes'; with hermes unobserved they never reach the deriver (verified in smoke: 0 work units).
Recall is about 'user' (user.chat; its agent can also search all session messages); the reader
context adds the user's and hermes's representations filtered by the question.
Workspaces other than 'bakeoff' write results under $BAKEOFF_DIR/results/smoke/ so smoke runs
never touch the real honcho_ingest.json / honcho_answers.jsonl.
"""
import argparse
import datetime as dt
import hashlib
import json
import re
import subprocess
import sys
import time
from pathlib import Path
from zoneinfo import ZoneInfo

from bakeoff import common  # noqa: E402

BASE_URL = "http://127.0.0.1:8010"
STACK = Path(__file__).resolve().parent / "honcho-stack"
DATA = common.DATA / "honcho"
TZ = ZoneInfo("America/New_York")  # corpus 'date' strings are local NY time
SPEAKER_RE = common.speaker_re()
PEER_OF = {common.USER_LABEL: "user", "Kanban dispatcher": "user", "Hermes": "hermes"}

SMOKE_QUESTIONS = [
    {"id": "smoke1", "question": "What is in these notes?"},
    {"id": "smoke2", "question": "What rules or conventions has the user set for how Hermes should work?"},
]


def client(workspace):
    from honcho import Honcho
    return Honcho(base_url=BASE_URL, workspace_id=workspace, api_key="local", timeout=600)


def route_results(workspace):
    if workspace != "bakeoff":
        common.RESULTS = common.RESULTS / "smoke"
        common.RESULTS.mkdir(parents=True, exist_ok=True)


def session_id(doc):
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", doc).strip("_")[:90]
    return f"{slug}-{hashlib.sha1(doc.encode()).hexdigest()[:8]}"


def split_episode(ep):
    """-> list of (peer_id, text, created_at datetime)."""
    base = dt.datetime.fromtimestamp(ep["ts"], tz=dt.UTC)
    text = ep["text"]
    if ep["kind"] == "note":
        return [("hermes", text, base)]
    matches = list(SPEAKER_RE.finditer(text))
    if not matches:
        return [("hermes" if ep["kind"] == "note" else "user", text, base)]
    out = []
    header = text[: matches[0].start()].strip()
    for i, m in enumerate(matches):
        body = text[m.end(): matches[i + 1].start() if i + 1 < len(matches) else len(text)].strip()
        if i == 0 and header:
            body = f"{header}\n{body}"
        if not body:
            continue
        ts = dt.datetime.strptime(m.group(1), "%Y-%m-%d %H:%M").replace(tzinfo=TZ)
        out.append((PEER_OF[m.group(2)], body, ts))
    return out


def queue_counts(h):
    q = h.queue_status()
    return q.pending_work_units, q.in_progress_work_units, q.total_work_units, q.completed_work_units


def wait_drain(h, poll=5, settle=3, max_secs=6 * 3600):
    """Wait until pending+in_progress stays 0 for `settle` consecutive polls."""
    t0, zeros, last = time.time(), 0, None
    while time.time() - t0 < max_secs:
        p, ip, tot, done = queue_counts(h)
        if (p, ip, done) != last:
            print(f"  queue: pending={p} in_progress={ip} completed={done}/{tot}  t={time.time() - t0:.0f}s", flush=True)
            last = (p, ip, done)
        zeros = zeros + 1 if p + ip == 0 else 0
        if zeros >= settle:
            return time.time() - t0, True
        time.sleep(poll)
    return time.time() - t0, False


def cmd_ingest(a):
    from honcho.api_types import PeerConfig
    route_results(a.workspace)
    h = client(a.workspace)
    user = h.peer("user", configuration=PeerConfig(observe_me=True))
    hermes = h.peer("hermes", configuration=PeerConfig(observe_me=True))
    user.set_configuration(PeerConfig(observe_me=True))
    hermes.set_configuration(PeerConfig(observe_me=True))
    peers = {"user": user, "hermes": hermes}
    log = common.IngestLog("honcho")
    sessions = {}
    n_msgs = 0
    for i, ep in enumerate(common.episodes()):
        if a.limit is not None and i >= a.limit:
            break
        t = time.time()
        try:
            sid = session_id(ep["doc"])
            s = sessions.get(sid)
            if s is None:
                s = h.session(sid, metadata={"doc": ep["doc"], "kind": ep["kind"]})
                s.add_peers([user, hermes])
                sessions[sid] = s
            meta = {"n": ep["n"], "doc": ep["doc"], "kind": ep["kind"], "date": ep["date"], "title": ep["title"]}
            msgs = [peers[p].message(txt, metadata=meta, created_at=ts) for p, txt, ts in split_episode(ep)]
            for j in range(0, len(msgs), 100):
                s.add_messages(msgs[j: j + 100])
            n_msgs += len(msgs)
            log.add(ep["n"], time.time() - t)
        except Exception as e:  # keep going; record the failure
            log.add(ep["n"], time.time() - t, ok=False, err=repr(e))
            print(f"  ep {ep['n']} FAILED: {e!r}", file=sys.stderr)
        if (i + 1) % 25 == 0:
            print(f"  posted {i + 1} episodes ({n_msgs} msgs)", flush=True)
            log.save(workspace=a.workspace, messages=n_msgs, sessions=len(sessions), drain_secs=None)
    post_secs = time.time() - log.t0
    print(f"posted {len(log.items)} episodes / {n_msgs} messages / {len(sessions)} sessions in {post_secs:.1f}s; waiting for deriver...", flush=True)
    log.save(workspace=a.workspace, messages=n_msgs, sessions=len(sessions), post_secs=round(post_secs, 1), drain_secs=None)
    drain, drained = wait_drain(h)
    log.save(workspace=a.workspace, messages=n_msgs, sessions=len(sessions), post_secs=round(post_secs, 1),
             drain_secs=round(drain, 1), drained=drained)
    print(f"drain {'done' if drained else 'TIMED OUT'} in {drain:.1f}s -> {log.path}")


def recall(h, question, reasoning_level):
    user = h.peer("user")
    t = time.time()
    native = user.chat(question, reasoning_level=reasoning_level)
    rep = user.representation(search_query=question, search_top_k=30, include_most_frequent=True, max_conclusions=60)
    rep_h = h.peer("hermes").representation(search_query=question, search_top_k=20, max_conclusions=40)
    hits = h.search(question, limit=12)
    secs = time.time() - t
    msgs = [{"session": m.session_id, "peer": m.peer_id, "created_at": str(m.created_at),
             "meta": {k: m.metadata.get(k) for k in ("doc", "date", "title")} if m.metadata else None,
             "content": m.content[:2500]} for m in hits]
    ctx = (f"## Honcho representation of peer 'user' (conclusions relevant to the question)\n{rep}\n\n"
           f"## Honcho representation of peer 'hermes' (Hermes' own notes/statements, question-filtered)\n{rep_h}\n\n"
           f"## Honcho workspace message search hits\n{json.dumps(msgs, ensure_ascii=False, indent=1)}")
    return native, ctx, secs


def cmd_ask(a):
    route_results(a.workspace)
    h = client(a.workspace)
    qs = SMOKE_QUESTIONS if a.smoke else common.questions()
    for q in qs:
        try:
            native, ctx, secs = recall(h, q["question"], a.reasoning_level)
        except Exception as e:
            native, ctx, secs = None, f"[recall error: {e!r}]", 0.0
            print(f"  {q['id']} recall FAILED: {e!r}", file=sys.stderr)
        rec = common.answer_with_reader("honcho", q, ctx, secs, native_answer=native)
        print(json.dumps({k: rec[k] for k in ("qid", "recall_secs", "reader_secs", "context_chars", "answer", "native_answer")},
                         ensure_ascii=False), flush=True)
    print(f"answers -> {common.RESULTS / 'honcho_answers.jsonl'}")


def cmd_footprint(a):
    ids = subprocess.run(["docker", "compose", "-p", "bakeoff-honcho", "ps", "-q"], capture_output=True, text=True).stdout.split()
    if ids:
        print(subprocess.run(["docker", "stats", "--no-stream", "--format",
                              "table {{.Name}}\t{{.MemUsage}}\t{{.CPUPerc}}"] + ids, capture_output=True, text=True).stdout)
    # Data lives in named docker volumes inside the colima VM (host bind mounts under ~/.hermes
    # are not shared into this colima VM), so measure the volumes, not $BAKEOFF_DIR/data/honcho.
    for vol in ("pgdata", "redis", "ollama"):
        name = f"bakeoff-honcho_{vol}"
        out = subprocess.run(["docker", "run", "--rm", "-v", f"{name}:/v:ro", "alpine", "du", "-sh", "/v"],
                             capture_output=True, text=True)
        print(f"volume {name}: {(out.stdout.split() or ['?'])[0]} {out.stderr.strip()[-200:]}")
    print(subprocess.run(["docker", "image", "ls", "--format", "{{.Repository}}:{{.Tag}}\t{{.Size}}",
                          "--filter", "reference=ghcr.io/plastic-labs/honcho", "--filter", "reference=pgvector/pgvector",
                          "--filter", "reference=redis", "--filter", "reference=ollama/ollama"], capture_output=True, text=True).stdout)


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    i = sp.add_parser("ingest"); i.add_argument("--limit", type=int); i.add_argument("--workspace", default="bakeoff")
    k = sp.add_parser("ask"); k.add_argument("--workspace", default="bakeoff")
    k.add_argument("--smoke", action="store_true", help="use 2 built-in smoke questions instead of questions_frozen.json")
    k.add_argument("--reasoning-level", default="low", choices=["minimal", "low", "medium", "high", "max"])
    sp.add_parser("footprint")
    a = ap.parse_args()
    {"ingest": cmd_ingest, "ask": cmd_ask, "footprint": cmd_footprint}[a.cmd](a)


if __name__ == "__main__":
    main()
