"""Round 3: replay the history turn by turn through a memory provider's real Hermes hooks.

This drives the same ``agent.memory_manager.MemoryManager`` object Hermes uses live, with the provider loaded by
Hermes' own loader (``plugins.memory.load_memory_provider``) from an isolated ``HERMES_HOME``. Nothing is called on
the provider directly except through the manager, so redaction, serialization and hook order are Hermes' own.

Per chat / Kanban session (oldest first, one fresh manager + provider instance per session, like a new Hermes
session):
    initialize_all(session_id, platform="cli", agent_context="primary", hermes_home=HOME)
    for each turn:  on_turn_start(n, user)  ->  sync_all(user, assistant, session_id, messages=[that turn])
                    -> wait for the background write to finish (stands in for the human's typing gap)
    on_session_end(all messages)  ->  shutdown_all()
Old memory-tool notes:  on_memory_write("add", "memory", text)  (what Hermes' built-in memory tool fires), or the
    provider's own "remember" tool when it ignores on_memory_write (``--notes tool:<name>:<arg>``).

Not called during ingest: prefetch / queue_prefetch (read-only; they do not change what is stored, and for some
providers each one is an LLM call).

Ask: each question is a new session's first turn: on_turn_start(1, q) -> prefetch_all(q) is exactly what Hermes
would inject. Optionally also the provider's search tool (``--tool``) and its own answer feature (``--native``).

Usage (the provider's venv must be able to import hermes-agent; HERMES_HOME is set from --home):
    python -m bakeoff.replay ingest --system hindsight --provider hindsight --home /path/home [--notes memory_write]
    python -m bakeoff.replay ask    --system hindsight --provider hindsight --home /path/home \
        [--tool 'hindsight_recall:query'] [--native 'hindsight_reflect:query']
Items come from BAKEOFF_DIR/corpus/replay_items.json (see bakeoff/replay_items.py).
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import threading
import time
from pathlib import Path


def _isolate(home: str) -> None:
    os.environ["HERMES_HOME"] = home
    # A Kanban worker env would make providers treat every replayed session as a worker run.
    for k in list(os.environ):
        if k.startswith("HERMES_KANBAN"):
            del os.environ[k]
    # Hermes loads $HERMES_HOME/.env at startup; plugin setup flows (e.g. mem0 OSS) save their keys there.
    if os.path.exists(os.path.join(home, ".env")):
        import inspect

        from hermes_cli.env_loader import load_hermes_dotenv
        want = {"hermes_home": home, "load_external_secrets": False, "home_elsewhere": False}
        params = inspect.signature(load_hermes_dotenv).parameters  # older Hermes (OpenViking's CI pin) lacks some kwargs
        load_hermes_dotenv(**{k: v for k, v in want.items() if k in params})


def _drain_provider_threads(provider, timeout: float) -> float:
    """Wait for writes a provider hands to its own threads/queues after sync_turn returns (Mem0's one-shot sync
    thread, Hindsight's retain queue, ...). Long-lived worker threads are never joined; only per-write threads
    (attribute name contains "sync", not "prefetch") and work queues (``queue.Queue.join``)."""
    import queue

    t0 = time.time()
    left = lambda: max(0.0, timeout - (time.time() - t0))  # noqa: E731
    for attr, v in list(vars(provider).items()):
        if "prefetch" in attr:
            continue
        if isinstance(v, queue.Queue):
            j = threading.Thread(target=v.join, daemon=True)
            j.start()
            j.join(timeout=left())
        elif isinstance(v, threading.Thread) and v.is_alive() and (
                ("sync" in attr and "sync" in (v.name or ""))
                or "session_end" in attr or "sleep" in attr):
            # (Hindsight aliases _sync_thread to its long-lived "hindsight-writer"; its queue is joined above.
            #  Mnemosyne's session-end consolidation keeps running past its own join timeout: wait for it.)
            v.join(timeout=left())
    return time.time() - t0


class Replayer:
    def __init__(self, args):
        self.a = args
        _isolate(args.home)
        from agent.memory_manager import MemoryManager  # noqa: E402  (after HERMES_HOME is set)
        from plugins.memory import load_memory_provider

        self.MemoryManager = MemoryManager
        self.load = load_memory_provider
        root = Path(os.environ.get("BAKEOFF_DIR", "bakeoff-run")).expanduser()
        self.root = root
        self.results = root / "results"
        self.results.mkdir(parents=True, exist_ok=True)

    def manager(self, session_id: str, title: str = ""):
        p = self.load(self.a.provider)
        if p is None:
            raise SystemExit(f"provider {self.a.provider!r} failed to load from {self.a.home}")
        m = self.MemoryManager()
        m.add_provider(p)
        kw = dict(session_id=session_id, platform="cli", hermes_home=self.a.home, agent_context="primary")
        if title:
            kw["session_title"] = title
        if self.a.user_id:
            kw["user_id"] = self.a.user_id
        m.initialize_all(**kw)
        if not m.providers or all(x.name == "builtin" for x in m.providers):
            raise SystemExit("provider was dropped during initialize_all")
        return m, p

    # ---------------------------------------------------------------- ingest
    def ingest(self):
        items = json.load(open(self.root / "corpus" / "replay_items.json"))
        if self.a.limit:
            items = items[: self.a.limit]
        state_p = self.results / f"{self.a.system}_replay_state.json"
        log_p = self.results / f"{self.a.system}_replay_log.jsonl"
        done = json.load(open(state_p))["done"] if state_p.exists() else 0
        t_start = time.time()
        hooks = {"initialize_all": 0, "on_turn_start": 0, "sync_all": 0, "on_session_end": 0,
                 "on_memory_write": 0, "tool:" + (self.a.notes or ""): 0, "shutdown_all": 0}
        for idx in range(done, len(items)):
            it = items[idx]
            t0 = time.time()
            err = None
            try:
                if it["type"] == "note":
                    m, p = self.manager(f"r3-note-{idx:04d}")
                    hooks["initialize_all"] += 1
                    if self.a.notes == "memory_write":
                        m.on_memory_write("add", "memory", it["content"])
                        hooks["on_memory_write"] += 1
                    else:
                        _, tool, arg = self.a.notes.split(":", 2)
                        out = m.handle_tool_call(tool, {arg: it["content"]})
                        hooks["tool:" + self.a.notes] += 1
                        if '"error"' in out[:40]:
                            err = out[:300]
                    m.flush_pending(timeout=self.a.turn_timeout)
                    _drain_provider_threads(p, self.a.turn_timeout)
                else:
                    sid = f"r3-{it['type']}-{idx:04d}"
                    m, p = self.manager(sid, it.get("title", ""))
                    hooks["initialize_all"] += 1
                    msgs = []
                    for n, t in enumerate(it["turns"], 1):
                        m.on_turn_start(n, t["user"])
                        pair = [{"role": "user", "content": t["user"]},
                                {"role": "assistant", "content": t["assistant"]}]
                        msgs += pair
                        m.sync_all(t["user"], t["assistant"], session_id=sid, messages=pair)
                        hooks["on_turn_start"] += 1
                        hooks["sync_all"] += 1
                        if not m.flush_pending(timeout=self.a.turn_timeout):
                            err = f"turn {n}: background write still running after {self.a.turn_timeout}s"
                        _drain_provider_threads(p, self.a.turn_timeout)
                    m.on_session_end(msgs)
                    hooks["on_session_end"] += 1
                    m.flush_pending(timeout=self.a.turn_timeout)
                    _drain_provider_threads(p, self.a.turn_timeout)
                m.shutdown_all()
                hooks["shutdown_all"] += 1
                drain = m.shutdown_drain_state
                if drain.get("status") == "timed_out":
                    err = f"shutdown drain timed out: {drain}"
            except SystemExit:
                raise
            except Exception as e:  # never swallow: log it, and stop if it keeps happening
                err = f"{type(e).__name__}: {e}"
            rec = {"idx": idx, "type": it["type"], "secs": round(time.time() - t0, 2), "err": err,
                   "turns": len(it.get("turns", [])) or 1}
            with open(log_p, "a") as f:
                f.write(json.dumps(rec) + "\n")
            print(f"[{idx}/{len(items)}] {it['type']:6} turns={rec['turns']:3} {rec['secs']:7.1f}s"
                  + (f"  ERR {err[:160]}" if err else ""), flush=True)
            json.dump({"done": idx + 1}, open(state_p, "w"))
            if self.a.pace:
                time.sleep(self.a.pace)
            if self.a.gate:  # stands in for the time between real sessions: let the server's queue empty
                import subprocess

                g0 = time.time()
                while subprocess.run(self.a.gate, shell=True).returncode != 0:
                    if time.time() - g0 > self.a.gate_max:
                        print(f"  gate still closed after {self.a.gate_max}s; continuing", flush=True)
                        break
                    time.sleep(5)
                gated = time.time() - g0
                if gated > 1:
                    with open(log_p, "a") as f:
                        f.write(json.dumps({"idx": idx, "gate_secs": round(gated, 1)}) + "\n")
        hp = self.results / f"{self.a.system}_replay_hooks.json"
        prev = json.load(open(hp)) if hp.exists() else {"wall_secs": 0, "hooks": {}}
        for k, v in hooks.items():
            prev["hooks"][k] = prev["hooks"].get(k, 0) + v
        prev["wall_secs"] = round(prev["wall_secs"] + time.time() - t_start, 1)
        json.dump(prev, open(hp, "w"), indent=1)
        print("hooks", json.dumps(prev))

    # ---------------------------------------------------------------- call (drain helpers)
    def call(self):
        """One provider tool call through the manager, e.g. a consolidation the provider exposes as a tool."""
        name, args = self.a.call.split(":", 1)
        m, p = self.manager("r3-drain")
        t0 = time.time()
        out = m.handle_tool_call(name, json.loads(args))
        m.flush_pending(timeout=self.a.turn_timeout)
        _drain_provider_threads(p, self.a.turn_timeout)
        m.shutdown_all()
        rec = {"tool": name, "args": json.loads(args), "secs": round(time.time() - t0, 1), "result": out[: self.a.call_result_chars]}
        with open(self.results / f"{self.a.system}_drain.jsonl", "a") as f:
            f.write(json.dumps(rec) + "\n")
        print(json.dumps(rec)[:2000])

    # ---------------------------------------------------------------- ask
    def ask(self):
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
        from bakeoff import common

        qs = common.questions()[: self.a.limit or None]
        done = set()
        ap = common.RESULTS / f"{self.a.system}_answers.jsonl"
        if ap.exists():
            done = {json.loads(line)["qid"] for line in open(ap)}
        for q in qs:
            if q["id"] in done:
                continue
            sid = f"r3-ask-{q['id']}"
            m, p = self.manager(sid)
            t0 = time.time()
            m.on_turn_start(1, q["question"])
            ctx = m.prefetch_all(q["question"], session_id=sid) or ""
            recall = time.time() - t0
            common.answer_with_reader(self.a.system, q, ctx or "(no memory available)", recall)
            if self.a.system_block:
                # Round 4 opt-in: what the provider adds to the system prompt at session start, plus the turn prefetch.
                t3 = time.time()
                blk = m.build_system_prompt() or ""
                both = "\n\n".join(x for x in (blk, ctx) if x)
                common.answer_with_reader(self.a.system + "+sysblock", q, both or "(no memory available)",
                                          recall + time.time() - t3)
            if self.a.tool:
                name, arg = self.a.tool.split(":", 1)
                t1 = time.time()
                targs = dict(json.loads(self.a.tool_args)) if self.a.tool_args else {}  # round 5: e.g. {"action": "search"}
                targs[arg] = q["question"]
                out = m.handle_tool_call(name, targs)
                both = (ctx + "\n\n" if ctx else "") + f"[{name} tool result]\n{out}"
                common.answer_with_reader(self.a.system + "+tool", q, both, recall + time.time() - t1)
            if self.a.native:
                name, arg = self.a.native.split(":", 1)
                t2 = time.time()
                out = m.handle_tool_call(name, {arg: q["question"]})
                secs = time.time() - t2
                try:
                    j = json.loads(out)
                    nat = j.get("result") or j.get("answer") or j.get("text") or out
                except Exception:
                    nat = out
                rec = {"system": self.a.system + "-native", "qid": q["id"], "question": q["question"],
                       "recall_secs": round(secs, 3), "reader_secs": 0, "context_chars": 0, "context": "",
                       "answer": str(nat).strip(), "native_answer": None}
                with open(common.RESULTS / f"{self.a.system}-native_answers.jsonl", "a") as f:
                    f.write(json.dumps(rec) + "\n")
            m.shutdown_all()
            print(f"{q['id']} recall={recall:.1f}s ctx={len(ctx)}", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("phase", choices=["ingest", "ask", "call"])
    ap.add_argument("--system", required=True)
    ap.add_argument("--provider", required=True)
    ap.add_argument("--home", required=True)
    ap.add_argument("--notes", default="memory_write", help="memory_write | tool:<tool_name>:<arg_key>")
    ap.add_argument("--tool", default="")
    ap.add_argument("--tool-args", default="", help='round 5: extra JSON args for --tool, e.g. \'{"action": "search"}\'')
    ap.add_argument("--call-result-chars", type=int, default=4000, help="call: chars of the tool result kept in _drain.jsonl")
    ap.add_argument("--system-block", action="store_true",
                    help="also score build_system_prompt() + prefetch as <system>+sysblock (round 4, default off)")
    ap.add_argument("--call", default="", help="<tool_name>:<json args> for the call phase")
    ap.add_argument("--native", default="")
    ap.add_argument("--user-id", default="")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--pace", type=float, default=0.0)
    ap.add_argument("--turn-timeout", type=float, default=900.0)
    ap.add_argument("--gate", default="", help="shell command polled after each item until it exits 0")
    ap.add_argument("--gate-max", type=float, default=1800.0)
    a = ap.parse_args()
    if os.environ.get("REPLAY_STACKDUMP"):  # debug aid: dump every thread's stack every N seconds
        import faulthandler

        faulthandler.dump_traceback_later(float(os.environ["REPLAY_STACKDUMP"]), repeat=True)
    logging.basicConfig(level=os.environ.get("REPLAY_LOG", "WARNING"),
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    r = Replayer(a)
    {"ingest": r.ingest, "ask": r.ask, "call": r.call}[a.phase]()


if __name__ == "__main__":
    main()
