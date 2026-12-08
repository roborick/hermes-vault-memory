"""Round-4 scale test: materialise one scale point (real corpus + the first N rows of the synthetic filler).

    python -m bakeoff.scale_build files  <scale_dir> <filler.jsonl> --rows N   # plain-md + vault notes + vault index
    python -m bakeoff.scale_build store  <scale_dir> <filler.jsonl> --rows N   # append filler sessions to a Hermes
                                                                              # state.db (agentsview reads it)
The real data comes from $BAKEOFF_DIR/data (plain-md, vault), exactly as used at 1x. The scale dir gets its own
corpus symlink and results/, so `BAKEOFF_DIR=<scale_dir> python -m bakeoff.run_baselines ask vault|grep` works as-is.
Writes <scale_dir>/results/build_<what>.json with counts, wall time and disk.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path


def rows(filler: str, n: int):
    with open(filler) as f:
        for i, line in enumerate(f):
            if i >= n:
                break
            yield json.loads(line)


def du(p: Path) -> int:
    out = subprocess.run(["du", "-sk", str(p)], capture_output=True, text=True).stdout.split()
    return int(out[0]) * 1024 if out else 0


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:48] or "note"


def build_files(a):
    from vault_memory.index import VaultIndex

    from .run_baselines import STOP

    src = Path(os.environ["BAKEOFF_DIR"]) / "data"
    out = Path(a.scale_dir)
    (out / "results").mkdir(parents=True, exist_ok=True)
    if not (out / "corpus").exists():
        os.symlink(Path(os.environ["BAKEOFF_DIR"]) / "corpus", out / "corpus")
    data = out / "data"
    for d in ("plain-md", "vault"):
        if (data / d).exists():
            shutil.rmtree(data / d)
        shutil.copytree(src / d, data / d)
    user = os.environ.get("BAKEOFF_USER_LABEL", "User")
    t0 = time.time()
    n = 0
    for r in rows(a.filler, a.rows):
        stamp = f"{r['date']} {r['time']}"
        body = "\n\n".join(f"[{stamp}] {txt}" for _, txt in r["turns"])
        (data / "plain-md" / f"{r['id']}.md").write_text(body + "\n", encoding="utf-8")
        y, m = r["date"][:4], r["date"][5:7]
        p = data / "vault" / "Sessions" / y / m / f"{r['date']}-{slug(r['title'])}_{r['id']}.md"
        p.parent.mkdir(parents=True, exist_ok=True)
        title = r["title"].replace('"', "'")
        blocks = []
        for role, txt in r["turns"]:
            who = user if role == "user" else "Hermes"
            blocks.append(f"**{who}** · {r['time']}\n\n[{stamp}] {txt}")
        p.write_text(f'---\ndate: {r["date"]}\ntime: "{r["time"]}"\nsource: cli\nsession_id: {r["id"]}\n'
                     f'title: "{title}"\nmessages: {len(r["turns"])}\ntags: [hermes/session]\n---\n\n# {title}\n\n'
                     + "\n\n".join(blocks) + "\n", encoding="utf-8")
        n += 1
    write_secs = time.time() - t0
    idx_path = data / "vault-index.sqlite"
    if idx_path.exists():
        idx_path.unlink()
    t1 = time.time()
    stats = VaultIndex(data / "vault", idx_path, stop=STOP).update()
    index_secs = time.time() - t1
    res = {"filler_rows": n, "write_secs": round(write_secs, 1), "vault_index_build_secs": round(index_secs, 1),
           "vault_index": stats, "disk_bytes": {"plain_md": du(data / "plain-md"), "vault_md": du(data / "vault"),
                                                "vault_index": idx_path.stat().st_size},
           "text_bytes_plain_md": sum(p.stat().st_size for p in (data / "plain-md").iterdir())}
    json.dump(res, open(out / "results" / "build_files.json", "w"), indent=1)
    print(res)


def build_store(a):
    import sqlite3

    from persistence.conversation.messages import NewMessage
    from persistence.conversation.sessions import NewSession
    from persistence_assembly import open_persistence, profile_scope

    home = Path(a.home)
    p = open_persistence(profile_scope(home=home), eager=True)
    t0 = time.time()
    n = msgs = 0
    stamps = []
    for r in rows(a.filler, a.rows):
        ts = time.mktime(time.strptime(f"{r['date']} {r['time']}", "%Y-%m-%d %H:%M"))
        p.sessions.create(NewSession(session_id=r["id"], source="cli", model="bakeoff"))
        p.sessions.set_title(r["id"], f"{r['title'][:70]} #{r['id']}")
        for role, txt in r["turns"]:
            p.messages.append(r["id"], NewMessage.from_live({"role": role, "content": txt, "timestamp": ts}))
            msgs += 1
        p.sessions.end(r["id"], "user_exit")
        stamps.append((ts, ts, ts, r["id"]))
        n += 1
        if n % 5000 == 0:
            print(n, round(time.time() - t0, 1), flush=True)
    p.close()
    with sqlite3.connect(home / "state.db") as db:  # replay clock, as replay_store does
        db.executemany("UPDATE sessions SET started_at=?, ended_at=?, last_activity_at=? WHERE id=?", stamps)
    res = {"filler_sessions": n, "filler_messages": msgs, "wall_secs": round(time.time() - t0, 1),
           "state_db_bytes": (home / "state.db").stat().st_size}
    out = Path(a.scale_dir) / "results"
    out.mkdir(parents=True, exist_ok=True)
    json.dump(res, open(out / "build_store.json", "w"), indent=1)
    print(res)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["files", "store"])
    ap.add_argument("scale_dir")
    ap.add_argument("filler")
    ap.add_argument("--rows", type=int, required=True)
    ap.add_argument("--home", help="Hermes home holding state.db (store)")
    a = ap.parse_args()
    (build_files if a.what == "files" else build_store)(a)


if __name__ == "__main__":
    main()
