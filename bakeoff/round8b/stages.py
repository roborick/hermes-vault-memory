"""Round 8b: round 7 failure-stage attribution, unchanged, with the Brutha v1.0.3 stores added to its store map.

  python -m bakeoff.round8b.stages dump <outdir>                     text dumps of the round 8b stores (private dir only)
  python -m bakeoff.round8b.stages <answers.jsonl> <dumpdir> <ctxdir> <out.jsonl>

R7 points at the round 8b round 7 work dir (r7h). The vault dump uses round 7's own dumper; the Brutha stores use
its sqlite_text over every .db file of the store.
"""
import os
import sys
from pathlib import Path

from bakeoff.round7 import stages as s7
from bakeoff.round7.dump_stores import sqlite_text

R7 = Path(os.environ["R7"])
NEW = {"brutha-docs+tool+hits": "brutha-docs", "brutha-docs+tool": "brutha-docs",
       "brutha-turn+tool+hits": "brutha-turn", "brutha-turn+tool": "brutha-turn"}
s7.STORE.update(NEW)


def dump(out: Path):
    out.mkdir(parents=True, exist_ok=True)
    for name in ("brutha-docs", "brutha-turn"):
        txt = "\n".join(sqlite_text(p) for p in sorted((R7 / "fakehome" / name / ".brutha").rglob("*.db")))
        (out / f"{name}.txt").write_text(txt)
        print(name, len(txt), "chars")


if __name__ == "__main__":
    if sys.argv[1] == "dump":
        dump(Path(sys.argv[2]))
    else:
        s7.main()
