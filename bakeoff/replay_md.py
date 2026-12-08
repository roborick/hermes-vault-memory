"""Round 3, plain Markdown + ripgrep: an agent with no memory plugin that keeps a Markdown log, appending each turn
to the session's file as it happens (one file per session, notes as one-line sessions). Recall is unchanged
(run_baselines.grep_recall over data/plain-md).

  python -m bakeoff.replay_md
"""
import json
import shutil
import time

from . import common
from .run_baselines import PLAIN


def main():
    items = json.load(open(common.ROOT / "corpus" / "replay_items.json"))
    if PLAIN.exists():
        shutil.rmtree(PLAIN)
    PLAIN.mkdir(parents=True)
    t0, appends = time.time(), 0
    for idx, it in enumerate(items):
        p = PLAIN / f"{idx:04d}.md"
        if it["type"] == "note":
            with open(p, "a", encoding="utf-8") as f:
                f.write(it["content"] + "\n")
            appends += 1
            continue
        for t in it["turns"]:
            with open(p, "a", encoding="utf-8") as f:
                f.write(f"{t['user']}\n\n{t['assistant']}\n\n")
            appends += 1
    out = {"files": len(items), "appends": appends, "wall_secs": round(time.time() - t0, 2)}
    json.dump(out, open(common.RESULTS / "grep_ingest.json", "w"), indent=1)
    print(out)


if __name__ == "__main__":
    main()
