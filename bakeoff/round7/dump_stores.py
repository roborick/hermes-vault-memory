"""Text dump of every system's store, for stage 1 of failure attribution ("is the current record in the store?").

  python -m bakeoff.round7.dump_stores <outdir> [system ...]

Dumps every text value of every table (SQLite), every line of JSONL stores, every note of the vault, and, for
Hindsight, memory_units.text + documents.original_text through psql. The dumps quote the owner's history: write them under
the private directory only.
"""
import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

R7 = Path(os.environ["R7"])  # the round 7 work directory (env.sh)


def sqlite_text(db: Path):
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    out = []
    for (tb,) in con.execute("select name from sqlite_master where type='table'"):
        if tb.endswith(("_data", "_idx", "_docsize", "_config", "_content")) and "fts" in tb.lower():
            continue  # FTS shadow tables duplicate the content table
        try:
            for row in con.execute(f'select * from "{tb}"'):
                vals = [v for v in row if isinstance(v, str) and len(v) > 3]
                if vals:
                    out.append(" | ".join(vals))
        except sqlite3.Error:
            continue
    con.close()
    return "\n".join(out)


def hindsight():
    pg = json.load(open(R7 / "fakehome/hindsight/.pg0/instances/hindsight-embed-bakeoff-r3/instance.json"))
    env = dict(os.environ, PGPASSWORD=pg["password"])
    psql = [str(R7 / "fakehome/hindsight/.pg0/installation/18.7.0/bin/psql"), "-h", "127.0.0.1", "-p", str(pg["port"]),
            "-U", "hindsight", "-d", "hindsight", "-At", "-c"]
    q = ("select fact_type || ': ' || text from memory_units where bank_id='hermes' union all "
         "select 'document: ' || coalesce(original_text, '') from documents where bank_id='hermes'")
    r = subprocess.run(psql + [q], capture_output=True, text=True, env=env, timeout=600, check=True)
    return r.stdout


SOURCES = {
    "vault": lambda: "\n\n".join(p.read_text(errors="ignore") for p in sorted((R7 / "data/vault").rglob("*.md"))),
    "session_search": lambda: sqlite_text(R7 / "homes/ss/state.db"),
    "agentsview_fts": lambda: sqlite_text(R7 / "data/agentsview/sessions.db"),
    "holo-factstore": lambda: sqlite_text(R7 / "homes/holo-factstore/memory_store.db"),
    "uteke-remember": lambda: sqlite_text(R7 / "data/uteke-remember/uteke.db"),
    "brutha-docs+tool+hits": lambda: "\n".join(sqlite_text(p) for p in (R7 / "fakehome/brutha-docs/.brutha").rglob("*.db")),
    "membukkit-best": lambda: (R7 / "mbhome/stores/r6-t4000/facts.jsonl").read_text(errors="ignore"),
    "hindsight": hindsight,
    "mnemoteca-agent": lambda: sqlite_text(R7 / "homes/mnemoteca-agent/data/mnemoteca.db"),
}

if __name__ == "__main__":
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    os.chmod(out, 0o700)
    for name in sys.argv[2:] or SOURCES:
        txt = SOURCES[name]()
        (out / f"{name}.txt").write_text(txt)
        print(name, len(txt))
