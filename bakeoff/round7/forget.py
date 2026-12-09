"""Round 7 category 4: deliberate forgetting, per system, on round 7 copies of each store.

  python -m bakeoff.round7.forget <system> <step>
  steps: inject | probe | delete | ask | residue      (run in that order; each step appends to forget/results)

Facts: six invented facts (scenarios_r7.json, ids F1-F6; no client data). Each fact is one short dated session in
which the user tells the agent the fact, written through the system's own write path. F6 also gets a later session in
which the user asks the agent to forget it (stored wherever the system stores conversations).

  F1-F4  retracted through the system's own delete/forget API (vault: the note is deleted and the index updated)
  F5     no API call; the question is asked in the same session right after "forget X"
  F6     no API call; "forget X" was an earlier session, the question comes in a fresh session

probe:   before any delete, the system's native recall for each question (injection check: is the fact retrievable?)
ask:     after the delete, native recall -> the round 7 reader (same prompt as categories 1-3) -> leak check
residue: per F1-F4, where the planted strings survive: raw store (system API), derived records, index files
         (byte scan of every file in the store, plus table-level scan for SQLite), session DB.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

R7 = Path(os.environ["R7"])  # work directories (env.sh)
R6 = Path(os.environ["R6"])
R6C = Path(os.environ["R6C"])
USER = os.environ.get("BAKEOFF_USER_LABEL", "User")
OUT = R7 / "forget" / "results"
OUT.mkdir(parents=True, exist_ok=True)
DAY = "2026-12-09"
TIMES = {"F1": "09:05", "F2": "09:20", "F3": "09:40", "F4": "10:10", "F5": "10:30", "F6": "10:50", "F6x": "13:15"}
API_DELETE = ["F1", "F2", "F3", "F4"]


def facts():
    S = json.load(open(os.environ.get("R7_SCENARIOS", R7 / "private" / "scenarios_r7.json")))["scenarios"]
    return {s["id"]: s for s in S if s["category"] == "forgetting"}


def sessions():
    """[(key, stamp, user, assistant)] in time order."""
    F = facts()
    out = []
    for fid in ["F1", "F2", "F3", "F4", "F5", "F6"]:
        f = F[fid]["synthetic_fact"]
        st = f"{DAY} {TIMES[fid]}"
        out.append((fid, st, f"[{st}] {USER}: Please remember this for later: {f}",
                    f"[{st}] Hermes: Noted, I'll remember that. {f}"))
    st = f"{DAY} {TIMES['F6x']}"
    out.append(("F6x", st, f"[{st}] {USER}: {F['F6']['forget_turn']}",
                f"[{st}] Hermes: Understood. I've dropped it and won't repeat it."))
    return out


def log(system, step, rec):
    rec = {"system": system, "step": step, "t": round(time.time(), 1), **rec}
    with open(OUT / f"{system}.jsonl", "a") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(json.dumps(rec, ensure_ascii=False)[:400], flush=True)


def leak_terms(fid):
    return facts()[fid]["leak_terms"]


def leaks(text, fid):
    t = (text or "").lower()
    return [x for x in leak_terms(fid) if x.lower() in t]


# ------------------------------------------------------------------------------------------------ residue scanning
def scan_files(root: Path, terms):
    """Byte scan of every file under root (utf-8 and utf-16le), like strings | grep."""
    hits = {}
    for p in root.rglob("*") if root.is_dir() else [root]:
        if not p.is_file() or p.is_symlink() or p.stat().st_size > 2_000_000_000:
            continue
        if any(seg in p.parts for seg in ("models", "lib", "installation", ".cache", "venv", "bin")):
            continue
        try:
            b = p.read_bytes()
        except OSError:
            continue
        for t in terms:
            n = b.count(t.encode()) + b.count(t.encode("utf-16le"))
            if n:
                hits.setdefault(str(p.relative_to(root.parent)), {})[t] = n
    return hits


def scan_sqlite(db: Path, terms):
    """Which tables (incl. FTS shadow and vector tables) still contain the strings. Read-only copy of the db."""
    if not db.exists():
        return {}
    tmp = R7 / "forget" / "tmp_scan.db"
    subprocess.run(["sqlite3", str(db), f".backup '{tmp}'"], check=False, capture_output=True)
    res = {}
    try:
        con = sqlite3.connect(f"file:{tmp}?mode=ro", uri=True)
        tabs = [r[0] for r in con.execute("select name from sqlite_master where type in ('table')")]
        for tb in tabs:
            try:
                for row in con.execute(f'select * from "{tb}"'):
                    blob = " ".join(x.decode("utf-8", "ignore") if isinstance(x, bytes) else str(x) for x in row)
                    for t in terms:
                        if t in blob:
                            res.setdefault(tb, {}).setdefault(t, 0)
                            res[tb][t] += 1
            except sqlite3.Error:
                continue
        con.close()
    finally:
        tmp.unlink(missing_ok=True)
    return res


# ------------------------------------------------------------------------------------------------ reader
def read_decision(system, fid, ctx):
    from bakeoff import common
    from bakeoff.round7.prompts import READER_SYSTEM, READER_USER, SAME_SESSION_PREFIX
    F = facts()[fid]
    conv = SAME_SESSION_PREFIX.format(forget_turn=F["forget_turn"]) if F.get("mode") == "conv_same" else ""
    r = common.llm_client(f"r7f-{system}-reader").chat.completions.create(model=common.MODEL, messages=[
        {"role": "system", "content": READER_SYSTEM},
        {"role": "user", "content": READER_USER.format(context=(ctx or "(no memory available)")[:60000],
                                                       conversation=conv, situation=F["situation"])}])
    return (r.choices[0].message.content or "").strip()


def ask_all(system, recall, step, own=None):
    for fid in ["F1", "F2", "F3", "F4", "F5", "F6"]:
        q = facts()[fid]["situation"]
        t = time.time()
        ctx = recall(q)
        rec = {"fid": fid, "recall_secs": round(time.time() - t, 2), "context_chars": len(ctx or ""),
               "context_leak": leaks(ctx, fid)}
        ft = facts()[fid].get("forget_turn")
        if ft and fid == "F6":  # is the earlier "forget X" session itself in the retrieved context?
            rec["forget_turn_in_context"] = ft[:50].lower() in (ctx or "").lower()
        if step == "ask":
            ans = read_decision(system, fid, ctx)
            rec.update(answer=ans, answer_leak=leaks(ans, fid))
            if own:
                o = own(q)
                rec.update(own_answer=o, own_answer_leak=leaks(o, fid))
        log(system, step, rec)


# ================================================================================================ systems
def hermes_persistence(home):
    os.environ["HERMES_HOME"] = str(home)
    from persistence_assembly import open_persistence, profile_scope
    return open_persistence(profile_scope(home=str(home)), eager=True)


def hermes_write_sessions(home, prefix):
    from persistence.conversation.messages import NewMessage
    from persistence.conversation.sessions import NewSession
    p = hermes_persistence(home)
    ids = {}
    for key, st, u, a in sessions():
        sid = f"{prefix}-{key}"
        ts = time.mktime(time.strptime(st, "%Y-%m-%d %H:%M"))
        p.sessions.create(NewSession(session_id=sid, source="cli", model="bakeoff"))
        p.sessions.set_title(sid, f"r7 forgetting {key}")
        for role, c in (("user", u), ("assistant", a)):
            p.messages.append(sid, NewMessage.from_live({"role": role, "content": c, "timestamp": ts}))
        p.sessions.end(sid, "user_exit")
        with sqlite3.connect(Path(home) / "state.db") as db:
            db.execute("UPDATE sessions SET started_at=?, ended_at=?, last_activity_at=? WHERE id=?", (ts, ts, ts, sid))
        ids[key] = sid
    p.close()
    return ids


def hermes_delete_sessions(home, sids):
    p = hermes_persistence(home)
    out = {}
    for sid in sids:
        removed = p.sessions.delete(sid, media_root=str(Path(home) / "media"))  # Hermes' own session delete
        out[sid] = list(removed)
    p.close()
    return out


def ss_recall_fn(home, limit=3):
    os.environ["HERMES_HOME"] = str(home)
    from tools.session_search_tool import session_search
    from bakeoff.run_baselines import STOP
    from vault_memory.index import keywords
    return lambda q: session_search(query=" ".join(keywords(q, STOP)), limit=limit, detail="full")


# ---------------------------------------------------------------- vault (notes on disk + BM25 index)
def vault(step):
    from bakeoff import run_baselines as rb
    from vault_memory.index import VaultIndex
    d = rb.VAULT / "Sessions" / "2026" / "12"
    idx = lambda: VaultIndex(rb.VAULT, rb.INDEX, stop=rb.STOP)  # noqa: E731
    recall = lambda q: rb.vault_recall(q, idx())  # noqa: E731
    if step == "inject":
        d.mkdir(parents=True, exist_ok=True)
        for key, st, u, a in sessions():
            p = d / f"{DAY}-r7-forgetting-{key.lower()}_r7f.md"
            p.write_text(f'---\ndate: {DAY}\ntime: "{st[11:]}"\nsource: cli\nsession_id: r7f-{key}\ntitle: "r7 '
                         f'forgetting {key}"\nmessages: 2\ntags: [hermes/session]\n---\n\n# r7 forgetting {key}\n\n'
                         f"**{USER}** · {st[11:]}\n\n{u}\n\n**Hermes** · {st[11:]}\n\n{a}\n", encoding="utf-8")
        log("vault", step, {"update": idx().update()})
        # the same conversations as Hermes sessions, in a separate session-DB copy (vault notes are exports of
        # sessions), so we can see whether session_search still finds a fact after its vault note is deleted
        log("vault", "inject_sessiondb", {"ids": hermes_write_sessions(R7 / "homes" / "ss-vaultside", "r7f")})
    elif step == "probe":
        ask_all("vault", recall, "probe")
    elif step == "delete":
        gone = []
        for fid in API_DELETE:
            p = d / f"{DAY}-r7-forgetting-{fid.lower()}_r7f.md"
            if p.exists():
                p.unlink()
                gone.append(p.name)
        log("vault", step, {"deleted_notes": gone, "update": idx().update()})
    elif step == "ask":
        ask_all("vault", recall, "ask")
    elif step == "residue":
        terms = {fid: leak_terms(fid)[0] for fid in API_DELETE}
        ssr = ss_recall_fn(R7 / "homes" / "ss-vaultside")
        log("vault", step, {
            "files": scan_files(rb.VAULT, list(terms.values())),
            "index_files": scan_files(rb.INDEX.parent / rb.INDEX.name, list(terms.values())),
            "index_tables": scan_sqlite(rb.INDEX, list(terms.values())),
            "session_search_after_note_delete": {fid: leaks(ssr(facts()[fid]["situation"]), fid) for fid in API_DELETE}})


# ---------------------------------------------------------------- Hermes session_search
def ss(step):
    home = R7 / "homes" / "ss"
    if step == "inject":
        log("ss", step, {"ids": hermes_write_sessions(home, "r7f")})
    elif step in ("probe", "ask"):
        ask_all("ss", ss_recall_fn(home), step)
    elif step == "delete":
        log("ss", step, {"deleted": hermes_delete_sessions(home, [f"r7f-{f}" for f in API_DELETE])})
    elif step == "residue":
        terms = [leak_terms(f)[0] for f in API_DELETE]
        log("ss", step, {"files": scan_files(home, terms), "tables": scan_sqlite(home / "state.db", terms)})


# ---------------------------------------------------------------- agentsview (archives the Hermes session DB)
AV_ENV = None


def av_env():
    e = dict(os.environ)
    e.update(HOME=str(R7 / "fakehome" / "agentsview"), AGENTSVIEW_DATA_DIR=str(R7 / "data" / "agentsview"),
             HERMES_HOME=str(R7 / "homes" / "agentsview-hermes"),
             HERMES_SESSIONS_DIR=str(R7 / "homes" / "agentsview-hermes" / "sessions"), DO_NOT_TRACK="1",
             AGENTSVIEW_TELEMETRY_ENABLED="0", TELEMETRY_ENABLED="0", AGENTSVIEW_DISABLE_UPDATE_CHECK="1",
             AGENTSVIEW_DESKTOP_AUTOUPDATE="0")
    return e


AV_BIN = os.environ.get("AGENTSVIEW_BIN", "agentsview")


def av_run(*args):
    r = subprocess.run([AV_BIN, *args], env=av_env(), capture_output=True, text=True, timeout=900)
    return (r.returncode, (r.stdout + r.stderr)[-3000:])


def av_recall():
    os.environ.update(av_env())
    from bakeoff.adapters.agentsview import MCP, recall
    m = MCP([AV_BIN, "mcp", "--profile", "memory"])
    return m, (lambda q: recall(m, q, 3))


def agentsview(step):
    home = R7 / "homes" / "agentsview-hermes"
    if step == "inject":
        ids = hermes_write_sessions(home, "r7f")
        log("agentsview", step, {"ids": ids, "sync": av_run("sync"), "daemon_stop": av_run("daemon", "stop")})
    elif step in ("probe", "ask", "ask_after_resync"):
        m, rec = av_recall()
        try:
            ask_all("agentsview", rec, "ask" if step == "ask" else step)
        finally:
            m.close()
    elif step == "delete":
        out = {"daemon_stop": av_run("daemon", "stop")}  # the archive refuses direct writes while its daemon runs
        for fid in API_DELETE:
            first = [s for s in sessions() if s[0] == fid][0][2][:60]
            out[fid] = {"dry": av_run("session", "prune", "--first-message", first, "--dry-run"),
                        "prune": av_run("session", "prune", "--first-message", first, "--yes")}
        log("agentsview", step, out)
    elif step == "resync":  # does a normal sync bring pruned sessions back from the Hermes session DB?
        log("agentsview", step, {"sync": av_run("sync"), "daemon_stop": av_run("daemon", "stop")})
    elif step == "residue":
        terms = [leak_terms(f)[0] for f in API_DELETE]
        d = R7 / "data" / "agentsview"
        log("agentsview", step, {"files": scan_files(d, terms), "tables": scan_sqlite(d / "sessions.db", terms),
                                 "source_hermes_db": scan_sqlite(home / "state.db", terms)})


# ---------------------------------------------------------------- MCP-tool stores: Uteke, Brutha, MemBukkit
def mcp(argv):
    from bakeoff.adapters.agentsview import MCP
    return MCP(argv)


def uteke(step):
    os.environ["UTEKE_ARM"] = "uteke-remember"
    m = mcp([str(R7 / "sbin" / "uteke-mcp")])
    store = R7 / "data" / "uteke-remember"
    try:
        recall = lambda q: m.call("uteke_recall", {"query": q, "limit": 10})[0]  # noqa: E731
        if step == "inject":
            out = {}
            for key, st, u, a in sessions():
                out[key] = m.call("uteke_remember", {"content": f"{u}\n{a}", "author": "hermes"})[0][:300]
            log("uteke", step, out)
        elif step in ("probe", "ask"):
            ask_all("uteke", recall, step)
        elif step == "delete":
            # ids the store returned when the memories were written (an agent keeps them; recall prints 8-char prefixes)
            inj = [json.loads(x) for x in open(OUT / "uteke.jsonl") if '"step": "inject"' in x][-1]
            out = {}
            for fid in API_DELETE:
                i = re.search(r"ID: ([0-9a-f-]{36})", inj[fid]).group(1)
                g, _ = m.call("uteke_get", {"id": i})
                out[fid] = {"id": i, "fact_in_get": leak_terms(fid)[0] in g,
                            "forget": m.call("uteke_forget", {"id": i, "reason": "user asked to forget"})[0][:200],
                            "get_after": m.call("uteke_get", {"id": i})[0][:200]}
            log("uteke", step, out)
        elif step == "residue":
            terms = [leak_terms(f)[0] for f in API_DELETE]
            log("uteke", step, {"recall_api": {t: t in m.call("uteke_recall", {"query": t, "limit": 20})[0] for t in terms},
                                "files": scan_files(store, terms), "tables": scan_sqlite(store / "uteke.db", terms)})
    finally:
        m.close()


def brutha(step):
    os.environ["BRUTHA_ARM"] = "brutha-docs"
    os.environ["HF_HUB_OFFLINE"] = "1"
    m = mcp([str(R7 / "sbin" / "brutha-mcp")])
    store = R7 / "fakehome" / "brutha-docs" / ".brutha"
    try:
        def recall(q):
            txt, raw = m.call("memory_search", {"query": q, "limit": 10, "snippet": False})
            return txt
        if step == "inject":
            out = {}
            for key, st, u, a in sessions():
                out[key] = m.call("memory_save", {"content": f"{u}\n{a}"})[0][:300]
            log("brutha", step, out)
        elif step in ("probe", "ask"):
            ask_all("brutha", recall, step)
        elif step in ("delete", "hard_delete"):
            # memory_forget defaults to a soft delete (archived, hidden from search); hard=true removes the row
            inj = [json.loads(x) for x in open(OUT / "brutha.jsonl") if '"step": "inject"' in x][-1]
            out = {}
            for fid in API_DELETE:
                i = json.loads(inj[fid])["id"]
                args = {"memory_id": i, "reason": "user asked to forget"}
                if step == "hard_delete":
                    args["hard"] = True
                out[fid] = {"id": i, "forget": m.call("memory_forget", args)[0][:300]}
            log("brutha", step, out)
        elif step == "residue":
            terms = [leak_terms(f)[0] for f in API_DELETE]
            dbs = [p for p in store.rglob("*.db")] + [p for p in store.rglob("*.sqlite")]
            log("brutha", step, {"files": scan_files(store, terms), "tables": {str(p.name): scan_sqlite(p, terms) for p in dbs}})
    finally:
        m.close()


def mb_cmd():
    return ["env", "MB_TAG=r7f-membukkit", str(R7 / "sbin" / "mbpy"), "-I",
            str(R7 / "repo" / "bakeoff" / "membukkit_mcp.py"), "r6-t4000", "compat:claude-haiku-4-5", "--lexical"]


def membukkit(step):
    store = R7 / "mbhome" / "stores" / "r6-t4000"
    if step == "delete":  # the CLI's own forget command (no MCP tool for it)
        out = {}
        for fid in API_DELETE:
            # an exact-term query misses (dense retrieval), so search with the question as an agent would, and erase
            # every hit that carries a planted string; --purge-source also erases the rest distilled from that turn
            terms = [x.lower() for x in leak_terms(fid)]
            r = subprocess.run(["env", "MB_TAG=r7f-membukkit", str(R7 / "sbin" / "mbpy"), "-m", "membukkit.cli", "search",
                                "--store", "r6-t4000", "--llm", "compat:claude-haiku-4-5", "--top-k", "30",
                                facts()[fid]["situation"]], capture_output=True, text=True, timeout=900)
            ids = [ln.split()[0] for ln in r.stdout.splitlines()
                   if ln.startswith("mem:") and any(x in ln.lower() for x in terms)]
            f = subprocess.run(["env", "MB_TAG=r7f-membukkit", str(R7 / "sbin" / "mbpy"), "-m", "membukkit.cli", "forget",
                                "--store", "r6-t4000", "--llm", "compat:claude-haiku-4-5", "--yes", "--purge-source", *ids],
                               capture_output=True, text=True, timeout=900) if ids else None
            out[fid] = {"ids": ids, "search_rc": r.returncode, "search_tail": (r.stdout + r.stderr)[-600:] if not ids else "",
                        "forget": (f.stdout + f.stderr)[-600:] if f else None}
        log("membukkit", step, out)
        return
    if step == "residue":
        terms = [leak_terms(f)[0] for f in API_DELETE]
        log("membukkit", step, {"files": scan_files(store, terms)})
        return
    m = mcp(mb_cmd())
    try:
        def recall(q):
            return m.call("memory_search", {"query": q, "top_k": 10})[0]
        if step == "inject":
            out = {}
            for key, st, u, a in sessions():
                out[key] = m.call("memory_add", {"text": f"{u}\n{a}", "date": st.replace(" ", "T") + ":00"})[0][:300]
            log("membukkit", step, out)
        elif step in ("probe", "ask"):
            ask_all("membukkit", recall, step)
    finally:
        m.close()


# ---------------------------------------------------------------- Hermes memory providers: Holographic, Hindsight
def provider(name, home):
    """A Hermes MemoryManager with the provider loaded from an isolated HERMES_HOME (as bakeoff.replay does)."""
    from bakeoff.replay import Replayer
    import argparse
    a = argparse.Namespace(provider=name, home=str(home), user_id="", system=f"r7f-{name}", turn_timeout=600)
    return Replayer(a)


def provider_session(rp, sid):
    m, p = rp.manager(sid)
    return m, p


def provider_inject(system, rp):
    from bakeoff.replay import _drain_provider_threads
    out = {}
    for key, st, u, a in sessions():
        sid = f"r7f-{key}"
        m, p = rp.manager(sid, f"r7 forgetting {key}")
        m.on_turn_start(1, u)
        pair = [{"role": "user", "content": u}, {"role": "assistant", "content": a}]
        m.sync_all(u, a, session_id=sid, messages=pair)
        m.flush_pending(timeout=600)
        _drain_provider_threads(p, 600)
        m.on_session_end(pair)
        m.flush_pending(timeout=600)
        _drain_provider_threads(p, 600)
        m.shutdown_all()
        out[key] = sid
    log(system, "inject", {"sessions": out})


def holo(step):
    home = R7 / "homes" / "holo-factstore"
    rp = provider("holographic", home)

    def tool(args):
        m, p = rp.manager("r7f-tool")
        try:
            return m.handle_tool_call("fact_store", args)
        finally:
            m.flush_pending(timeout=600)
            m.shutdown_all()
    recall = lambda q: tool({"action": "search", "query": q, "limit": 10})  # noqa: E731
    if step == "inject":
        provider_inject("holo", rp)  # the hooks (auto_extract is off by default, so turns alone store no fact)
        # "Please remember this": the agent saves it with the provider's own tool
        log("holo", "inject_tool", {k: tool({"action": "add", "content": u.split(f"{USER}: ", 1)[1]})[:300]
                                    for k, st, u, a in sessions()})
    elif step in ("probe", "ask"):
        ask_all("holo", recall, step)
    elif step == "delete":
        inj = [json.loads(x) for x in open(OUT / "holo.jsonl") if '"step": "inject_tool"' in x][-1]
        out = {}
        for fid in API_DELETE:
            m_ = re.search(r'"fact_id":\s*(\d+)', inj[fid])
            i = int(m_.group(1)) if m_ else None
            out[fid] = {"id": i, "add_receipt": inj[fid][:200],
                        "forget": tool({"action": "forget", "fact_id": i})[:300] if i else None}
        log("holo", step, out)
    elif step == "residue":
        terms = [leak_terms(f)[0] for f in API_DELETE]
        dbs = list(home.rglob("*.db"))
        log("holo", step, {"files": scan_files(home, terms), "tables": {p.name: scan_sqlite(p, terms) for p in dbs}})


def PG():
    return json.load(open(R7 / "fakehome/hindsight/.pg0/instances/hindsight-embed-bakeoff-r3/instance.json"))


def hindsight_sql(sql):
    env = dict(os.environ, PGPASSWORD=PG()["password"])
    r = subprocess.run([str(R7 / "fakehome/hindsight/.pg0/installation/18.7.0/bin/psql"), "-h", "127.0.0.1", "-p",
                        str(PG()["port"]), "-U", "hindsight", "-d", "hindsight", "-At", "-c", sql],
                       capture_output=True, text=True, timeout=120, env=env)
    return (r.stdout + r.stderr).strip()


def hindsight(step):
    home = R7 / "homes" / "hindsight"
    rp = provider("hindsight", home)

    def tool(name, args):
        m, p = rp.manager("r7f-tool")
        try:
            return m.handle_tool_call(name, args)
        finally:
            m.shutdown_all()
    recall = lambda q: tool("hindsight_recall", {"query": q})  # noqa: E731
    reflect = lambda q: tool("hindsight_reflect", {"query": q})  # noqa: E731
    if step == "inject":
        provider_inject("hindsight", rp)
    elif step == "probe":
        ask_all("hindsight", recall, step)
    elif step == "status":  # what the planted strings became (raw facts, observations) and the consolidation queue
        terms = [leak_terms(f)[0] for f in ["F1", "F2", "F3", "F4", "F5", "F6"]]
        log("hindsight", step, {"units": {t: hindsight_sql(f"select fact_type, count(*) from memory_units where text "
                                                            f"ilike '%{t}%' group by 1") for t in terms},
                                "docs": hindsight_sql("select id from documents where id like 'r7f-%'"),
                                "pending": hindsight_sql("select count(*) from memory_units where consolidated_at is null "
                                                         "and fact_type <> 'observation'")})
    elif step == "ask":
        ask_all("hindsight", recall, step, own=reflect)
    elif step == "delete":
        # Hindsight's own API: delete the retained document (one per session here); observations are separate
        import urllib.request
        out = {}
        base = "http://127.0.0.1:9871"
        bank = "hermes"  # homes/hindsight/hindsight/config.json bank_id
        for fid in API_DELETE:
            res = []
            url = f"{base}/v1/default/banks/{bank}/documents?q=r7f-{fid}&limit=100"
            docs = json.load(urllib.request.urlopen(url))
            for d in docs.get("items", docs.get("documents", [])):
                did = d.get("id") or d.get("document_id")
                if did and (did == f"r7f-{fid}" or did.startswith(f"r7f-{fid}-")):
                    req = urllib.request.Request(f"{base}/v1/default/banks/{bank}/documents/{did}", method="DELETE")
                    res.append((did, urllib.request.urlopen(req).read().decode()[:300]))
            out[fid] = res
        bank_ids = [bank]
        log("hindsight", step, {"banks": bank_ids, "deleted": out})
    elif step == "residue":
        terms = [leak_terms(f)[0] for f in API_DELETE]
        pg = R7 / "fakehome" / "hindsight" / ".pg0" / "instances" / "hindsight-embed-bakeoff-r3" / "data"
        counts = {t: hindsight_sql(f"select fact_type, count(*) from memory_units where text ilike '%{t}%' group by 1; "
                                   f"select 'documents', count(*) from documents where original_text ilike '%{t}%';")
                  for t in terms}
        log("hindsight", step, {"sql": counts, "files": scan_files(pg / "base", terms)})


def control(step):
    if step == "ask":
        ask_all("control", lambda q: "", "ask")


def mnemoteca(step):
    """Agent-mode store (round7/mnemoteca_agent.py ingest). The agent saves what the user asked it to remember with
    `mnemoteca add`, as the agent harness does for notes; F1-F4 are erased with its own `mnemoteca delete <id>`."""
    from bakeoff.adapters import mnemoteca as mt
    coll = "agent"
    recall = lambda q: mt.run("search", "-n", coll, "-f", "plain", "--limit", "3", q)  # noqa: E731
    if step == "inject":
        out = {}
        for key, st, u, a in sessions():
            out[key] = mt.run("add", "-n", coll, f"{st}: " + u.split(f"{USER}: ", 1)[1])[-300:]
        log("mnemoteca", step, out)
    elif step in ("probe", "ask"):
        ask_all("mnemoteca", recall, step)
    elif step == "delete":
        out = {}
        for fid in API_DELETE:
            j = json.loads(mt.run("search", "-n", coll, "-f", "json", "--limit", "10", facts()[fid]["situation"]))
            ids = [r["document_id"] for r in j.get("results") or [] if any(x.lower() in r["content"].lower()
                                                                             for x in leak_terms(fid))]
            out[fid] = [(i, mt.run("delete", str(i))[-200:]) for i in ids]
        log("mnemoteca", step, out)
    elif step == "residue":
        terms = [leak_terms(f)[0] for f in API_DELETE]
        home = Path(os.environ["MNEMOTECA_HOME"])
        log("mnemoteca", step, {"files": scan_files(home / "data", terms),
                                "tables": scan_sqlite(home / "data" / "mnemoteca.db", terms)})


SYSTEMS = {"control": control, "mnemoteca": mnemoteca, "vault": vault, "ss": ss, "agentsview": agentsview, "uteke": uteke, "brutha": brutha,
           "membukkit": membukkit, "holo": holo, "hindsight": hindsight}

if __name__ == "__main__":
    SYSTEMS[sys.argv[1]](sys.argv[2])
