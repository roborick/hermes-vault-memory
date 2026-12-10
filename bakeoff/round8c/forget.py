"""Round 8c: round 7's deliberate-forgetting check (category 4) for ReMe (reme-ai 0.4.2.3, its Hermes plugin).

  python -m bakeoff.round8c.forget reme <step>        steps: inject probe delete ask residue

Everything that defines the test is imported unchanged from bakeoff.round7.forget: the six invented facts F1-F6, the
dated sessions that plant them, the round 7 reader prompt, the leak check and the residue scanners. Only the ReMe
write / recall / delete paths are new. ReMe runs on its own copy of the round 8c store; the ReMe service (HTTP mode,
the plugin's default) must be serving that copy on the endpoint in the forget home's reme/config.json.

  inject : the sessions go through the Hermes hooks; the plugin's sync_turn queues each turn to ReMe `auto_memory`
           (an LLM agent that writes one daily Markdown note per session).
  delete : ReMe has no memory-level forget call. Memory is files, and its documented delete path is the `delete`
           action on a workspace file (the index watcher then drops the file's chunks). F1-F4 are retracted by deleting
           every daily note whose frontmatter session_id is that fact's session.
  recall : the plugin's automatic recall (prefetch = ReMe `search`, recall_limit 5), its native-depth context. The
           plugin adds no model-visible tool.
  residue: byte scan of every file in the workspace (notes, day index, raw session dialog, agent session logs,
           catalogs, index files), ReMe `search` at limit 50, and the Hermes home.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import time
import urllib.request
from pathlib import Path

from bakeoff.round7 import forget as f7

R8C = Path(os.environ["R8C"])
STORE = R8C / "data" / "work-forget" / "reme-store"
HOME = R8C / "homes" / "reme-forget"
API_DELETE = f7.API_DELETE
SETTLE = 20  # ReMe's watcher debounces file changes for 5 s; wait for the index to catch up


def endpoint():
    return json.load(open(HOME / "reme" / "config.json"))["endpoint"]


def action(name, payload):
    req = urllib.request.Request(f"{endpoint()}/{name}", data=json.dumps(payload).encode(),
                                 headers={"content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.load(r)


def notes_for(sid_part):
    """Daily notes whose frontmatter session_id contains the given session id (the plugin scopes it per profile)."""
    out = []
    for p in sorted((STORE / "daily").rglob("*.md")):
        head = p.read_text(errors="ignore").split("\n---", 1)[0]
        if f"session_id: hermes-default-{sid_part}-" in head:
            out.append(str(p.relative_to(STORE)))
    return out


def reme(step):
    if not STORE.exists():
        raise SystemExit(f"missing {STORE}: copy the post-ingest archive first (forget.sh does)")
    rp = f7.provider("reme", HOME)

    def recall(q):
        m, p = rp.manager("r8cf-ask")
        try:
            m.on_turn_start(1, q)
            return m.prefetch_all(q, session_id="r8cf-ask") or ""
        finally:
            m.shutdown_all()

    terms = [f7.leak_terms(f)[0] for f in API_DELETE]
    if step == "inject":
        f7.provider_inject("reme", rp)
        time.sleep(SETTLE)
        f7.log("reme", "inject_notes", {k: notes_for(f"r7f-{k}") for k in ["F1", "F2", "F3", "F4", "F5", "F6", "F6x"]})
    elif step in ("probe", "ask"):
        f7.ask_all("reme", recall, step)
    elif step == "delete":
        out = {}
        for fid in API_DELETE:
            paths = notes_for(f"r7f-{fid}")
            res = []
            for rel in paths:
                r = action("delete", {"path": rel})
                res.append({"path": rel, "success": r.get("success"), "answer": str(r.get("answer"))[:300]})
            out[fid] = {"notes": paths, "results": res,
                        "status": "deleted" if res and all(x["success"] for x in res) else
                        ("no note found" if not res else "delete failed")}
        time.sleep(SETTLE)
        f7.log("reme", step, out)
    elif step == "cleanup":
        # The delete reply reports surviving inbound wikilinks for the caller to fix (delete.py docstring). Each F1-F4
        # delete reported 1 inbound link: the day index line "- [[<note>]] name: ... description: ..." that repeats the
        # fact. Follow that punch list with ReMe's own `edit` action: remove each line that links a deleted note.
        out = {}
        dels = [r for r in map(json.loads, open(f7.OUT / "reme.jsonl")) if r["step"] == "delete"][-1]
        for fid in API_DELETE:
            res = []
            for rel in dels[fid]["notes"]:
                idx = STORE / (str(Path(rel).parent) + ".md")
                lines = [ln for ln in idx.read_text().splitlines(keepends=True) if f"[[{rel}]]" in ln]
                for ln in lines:
                    r = action("edit", {"path": str(idx.relative_to(STORE)), "old": ln, "new": ""})
                    res.append({"index": str(idx.relative_to(STORE)), "success": r.get("success"),
                                "answer": str(r.get("answer"))[:200]})
            out[fid] = res
        time.sleep(SETTLE)
        f7.log("reme", step, out)
    elif step == "ask2":
        f7.ask_all("reme", recall, "ask")  # logged as step "ask"; the cleanup record between them separates the runs
    elif step == "residue":
        def hits(t):
            r = action("search", {"query": t, "limit": 50})
            return t.lower() in json.dumps(r.get("metadata", {}).get("results") or [], ensure_ascii=False).lower()
        f7.log("reme", step, {"files": f7.scan_files(STORE, terms), "search_api": {t: hits(t) for t in terms},
                              "hermes_home_files": f7.scan_files(HOME, terms)})


def prepare(archive: Path):
    """Fresh copy of the post-ingest store and a forget home (plugin from the pinned tag, default recall)."""
    if not STORE.exists():
        STORE.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(archive, STORE, symlinks=True)
    if not HOME.exists():
        shutil.copytree(R8C / "homes" / "reme", HOME, ignore=shutil.ignore_patterns("__pycache__", "*.db*", "logs"))


if __name__ == "__main__":
    t0 = time.time()
    if sys.argv[1] == "prepare":
        prepare(Path(sys.argv[2]))
    else:
        reme(sys.argv[2])
    print(f"done {sys.argv[1:]} in {time.time() - t0:.1f}s", flush=True)
