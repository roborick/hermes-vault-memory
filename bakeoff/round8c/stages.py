"""Round 8c: round 7 failure-stage attribution, unchanged, with the ReMe arms added to its store map.

  python -m bakeoff.round8c.stages dump <outdir>                     text dump of the ReMe store (private dir only)
  python -m bakeoff.round8c.stages <answers.jsonl> <dumpdir> <ctxdir> <out.jsonl>

The dump is every Markdown file in the post-ingest workspace (daily notes, day indexes, digest), which is everything
ReMe's search can return.
"""
import os
import sys
from pathlib import Path

from bakeoff.round7 import stages as s7

R8C = Path(os.environ["R8C"])
ARCH = R8C / "archive"
s7.STORE.update({"reme": "reme", "reme+read": "reme", "reme+notes": "reme-notes"})


def dump(out: Path):
    out.mkdir(parents=True, exist_ok=True)
    for name, d in (("reme", ARCH / "reme-store.postingest"), ("reme-notes", ARCH / "reme-notes-store.postfeed")):
        txt = "\n".join(p.read_text(errors="ignore") for p in sorted(d.rglob("*.md")))
        (out / f"{name}.txt").write_text(txt)
    os.chmod(out, 0o700)
    print("dumped", sorted(p.name for p in out.iterdir()))


if __name__ == "__main__":
    if sys.argv[1] == "dump":
        dump(Path(sys.argv[2]))
    else:
        s7.main()
