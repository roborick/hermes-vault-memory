"""Round 8: round 7 failure-stage attribution, unchanged, with the round 8 systems added to its store map.

  python -m bakeoff.round8.stages dump <outdir>                      text dumps of the round 8 stores (private dir only)
  python -m bakeoff.round8.stages <answers.jsonl> <dumpdir> <ctxdir> <out.jsonl>

Dumps use round 7's own sqlite_text for nyx and read every note for the mdvault folders.
"""
import os
import sys
from pathlib import Path

from bakeoff.round7 import stages as s7
from bakeoff.round7.dump_stores import sqlite_text

R8 = Path(os.environ["R8"])
ARCH = R8 / "data" / "archive"
NEW = {"mdvault-hooks": "mdvault-hooks", "mdvault-vaultdir": "mdvault-vaultdir",
       "mdvault-vaultdir+read": "mdvault-vaultdir", "mdvault-rawdir": "mdvault-rawdir",
       "mdvault-rawdir+read": "mdvault-rawdir", "nyx": "nyx", "nyx-llm": "nyx-llm"}
s7.STORE.update(NEW)


def dump(out: Path):
    out.mkdir(parents=True, exist_ok=True)
    for name, d in (("mdvault-hooks", "mdvault-hooks-vault"), ("mdvault-vaultdir", "mdvault-vaultdir"),
                    ("mdvault-rawdir", "mdvault-rawdir")):
        txt = "\n".join(p.read_text(errors="ignore") for p in sorted((ARCH / f"{d}.postingest").rglob("*.md")))
        (out / f"{name}.txt").write_text(txt)
    for name in ("nyx", "nyx-llm"):
        d = ARCH / f"{name}-store.postingest"
        if d.exists():
            (out / f"{name}.txt").write_text("\n".join(sqlite_text(p) for p in sorted(d.rglob("*.db"))))
    os.chmod(out, 0o700)
    print("dumped", sorted(p.name for p in out.iterdir()))


if __name__ == "__main__":
    if sys.argv[1] == "dump":
        dump(Path(sys.argv[2]))
    else:
        s7.main()
