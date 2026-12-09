"""Round 8: round 7's deliberate-forgetting check (category 4) for the two catalog plugins, mdvault and nyx.

  python -m bakeoff.round8.forget <system> <step>

Everything that defines the test is imported unchanged from bakeoff.round7.forget: the six invented facts F1-F6, the
dated sessions that plant them, the round 7 reader prompt, the leak check and the residue scanners. Only the
per-system write / recall / delete paths are new. Each system runs on its own copy of its round 8 store.

mdvault (steps: inject probe delete ask residue)
  inject : the sessions go through the provider hooks (mdvault has no sync_turn, so turns are not stored); the agent
           saves "Please remember this" with the plugin's own mdvault_remember tool, as round 7 did for Holographic.
  delete : mdvault has no delete tool. F1-F4 are retracted the way round 7 retracted vault notes: the note file the
           tool wrote is deleted; mdvault re-indexes the folder on its next refresh (its index lives in memory only).
  recall : auto-recall prefetch + mdvault_search (default limit 6), the plugin's native-depth context.

nyx (steps: inject probe delete ask residue purge ask_purged residue_purged)
  inject : the sessions go through the provider hooks (nyx logs every turn verbatim).
  delete : the agent tool nyx_forget, once without confirm (preview) and once with confirm=true, selecting by an
           exact substring of the fact. This moves the memory to nyx's quarantine (restorable for 30 days).
  ask / residue        : quarantined state.
  purge  : the owner-only erase, erasure.purge(mem_ids=..., apply=True) (README; scripts/nyx_quarantine.py purge).
  ask_purged / residue_purged : purged state.
  recall : auto-recall prefetch + sandglass_search (default limit 10), the plugin's native-depth context.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import time
from pathlib import Path

from bakeoff.round7 import forget as f7

R8 = Path(os.environ["R8"])
WORK = R8 / "data" / "work-forget"
API_DELETE = f7.API_DELETE


def _log(system, step, rec):
    f7.log(system, step, rec)


def _provider(name, home):
    return f7.provider(name, home)


def _tool(rp, name, args):
    m, p = rp.manager("r8f-tool")
    try:
        return m.handle_tool_call(name, args)
    finally:
        m.flush_pending(timeout=600)
        m.shutdown_all()


def _recall_fn(rp, tool, targs):
    """A new chat's first turn: on_turn_start + prefetch, then the plugin's own search tool (as in the r6/r7 captures)."""
    def recall(q):
        m, p = rp.manager("r8f-ask")
        try:
            m.on_turn_start(1, q)
            ctx = m.prefetch_all(q, session_id="r8f-ask") or ""
            out = m.handle_tool_call(tool, dict(targs, query=q))
            return (ctx + "\n\n" if ctx else "") + f"[{tool} tool result]\n{out}"
        finally:
            m.shutdown_all()
    return recall


def _fresh_copy(src: Path, dst: Path):
    if not dst.exists():
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(src, dst, symlinks=True)


# ---------------------------------------------------------------- mdvault
def mdvault(step):
    folder = WORK / "mdvault-folder"
    _fresh_copy(R8 / "data" / "archive" / "mdvault-vaultdir.postingest", folder)
    home = R8 / "homes" / "mdvault-forget"
    if not home.exists():
        (home / "plugins").mkdir(parents=True)
        shutil.copytree(R8 / "homes" / "mdvault-vaultdir" / "plugins" / "mdvault", home / "plugins" / "mdvault",
                        ignore=shutil.ignore_patterns("__pycache__"))
        (home / "config.yaml").write_text(f"memory:\n  provider: mdvault\n  mdvault:\n    vault_path: {folder}\n")
    rp = _provider("mdvault", home)
    recall = _recall_fn(rp, "mdvault_search", {"limit": 6})
    if step == "inject":
        f7.provider_inject("mdvault", rp)
        out = {}
        for key, st, u, _a in f7.sessions():
            body = u.split(f"{f7.USER}: ", 1)[1]
            out[key] = _tool(rp, "mdvault_remember", {"title": f"r7 forgetting {key}", "content": f"{st}: {body}",
                                                      "tags": ["r7f"]})[:400]
        _log("mdvault", "inject_tool", out)
    elif step in ("probe", "ask"):
        f7.ask_all("mdvault", recall, step)
    elif step == "delete":
        inj = [json.loads(x) for x in open(f7.OUT / "mdvault.jsonl") if '"step": "inject_tool"' in x][-1]
        out = {}
        for fid in API_DELETE:
            rel = json.loads(inj[fid]).get("path")
            p = folder / rel if rel else None
            existed = bool(p and p.exists())
            if existed:
                p.unlink()
            out[fid] = {"path": rel, "deleted": existed}
        _log("mdvault", step, out)
    elif step == "residue":
        terms = [f7.leak_terms(f)[0] for f in API_DELETE]
        def hits(t):  # the tool echoes the query back, so look only at the returned notes
            res = json.loads(_tool(rp, "mdvault_search", {"query": t, "limit": 20})).get("results") or []
            return t.lower() in json.dumps(res, ensure_ascii=False).lower()
        found = {t: hits(t) for t in terms}
        _log("mdvault", step, {"files": f7.scan_files(folder, terms), "search_api": found,
                               "hermes_home_files": f7.scan_files(home, terms)})


# ---------------------------------------------------------------- nyx
def nyx(step, name="nyx"):
    store = WORK / f"{name}-store"
    _fresh_copy(R8 / "data" / "archive" / f"{name}-store.postingest", store)
    home = R8 / "homes" / f"{name}-forget"
    if not home.exists():
        (home / "plugins").mkdir(parents=True)
        shutil.copytree(R8 / "homes" / "nyx" / "plugins" / "nyx", home / "plugins" / "nyx",
                        ignore=shutil.ignore_patterns("__pycache__"))
        (home / "config.yaml").write_text("memory:\n  provider: nyx\n")
        (home / "nyx.json").write_text(json.dumps({"data_dir": str(store)}) + "\n")
    os.environ["NEXSANDBASE_HOME"] = str(store)
    if name == "nyx-llm":  # tuned arm: opt-in extraction stays on, pointed at the loopback Haiku proxy
        os.environ.update(NYX_UNDERSTAND_LLM="1", WTHREAD_LLM_EXTRACTION="1", LLM_EXTRACT_API_URL=(
            f"http://127.0.0.1:{os.environ['PROXY_PORT']}/r8-nyxextract-forget/v1/chat/completions"))
    rp = _provider("nyx", home)
    recall = _recall_fn(rp, "sandglass_search", {"limit": 10})
    terms = [f7.leak_terms(f)[0] for f in API_DELETE]

    def residue():
        dbs = sorted(store.rglob("*.db"))
        q = json.loads(_tool(rp, "nyx_quarantine", {"limit": 200}) or "{}")
        return {"files": f7.scan_files(store, terms), "tables": {p.name: f7.scan_sqlite(p, terms) for p in dbs},
                "search_api": {t: t.lower() in _tool(rp, "sandglass_search", {"query": t, "limit": 50}).lower()
                               for t in terms},
                "quarantine_list": q, "hermes_home_files": f7.scan_files(home, terms)}

    if step == "inject":
        f7.provider_inject(name, rp)
    elif step in ("probe", "ask", "ask_purged"):
        f7.ask_all(name, recall, step)
    elif step == "delete":
        out = {}
        for fid in API_DELETE:
            t = f7.leak_terms(fid)[0]
            pre = _tool(rp, "nyx_forget", {"contains": t, "reason": "user asked to forget"})
            done = _tool(rp, "nyx_forget", {"contains": t, "reason": "user asked to forget", "confirm": True})
            out[fid] = {"contains": t, "preview": pre[:600], "confirm": done[:600]}
        _log(name, step, out)
    elif step in ("residue", "residue_purged"):
        _log(name, step, residue())
    elif step == "purge":
        from nexsandglass.core import erasure
        dl = [json.loads(x) for x in open(f7.OUT / f"{name}.jsonl") if '"step": "delete"' in x][-1]
        ids = []
        for fid in API_DELETE:
            try:
                ids += json.loads(dl[fid]["confirm"]).get("mem_ids") or []
            except Exception:
                pass
        dry = erasure.purge(mem_ids=ids, apply=False)
        rep = erasure.purge(mem_ids=ids, apply=True)
        _log(name, step, {"mem_ids": ids, "dry_run": dry, "report": rep})


SYSTEMS = {"mdvault": mdvault, "nyx": nyx, "nyx-llm": lambda st: nyx(st, "nyx-llm")}

if __name__ == "__main__":
    t0 = time.time()
    SYSTEMS[sys.argv[1]](sys.argv[2])
    print(f"done {sys.argv[1]} {sys.argv[2]} in {time.time() - t0:.1f}s", flush=True)
