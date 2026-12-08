"""Round 6 capture for the LLM-free baselines (vault BM25 index, plain grep) at default and padded depth.

  python -I r6_baselines_cap.py ingest            # build data/vault + index and data/plain-md (same code as rounds 3-5)
  python -I r6_baselines_cap.py cap <vault|grep> <native|pad>
native = round 3-5 settings (top 8 files/notes, 6,000 chars each). pad = top 40, same per-file cap, same ranking, so
the first 8 hits are identical to native and later hits only extend the context (needed for the ~33k budget).
"""
import sys
import time

from bakeoff import common, run_baselines as rb
from vault_memory.index import VaultIndex

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from r6cap import capture  # noqa: E402  (also patches common)


def main():
    cmd = sys.argv[1]
    if cmd == "ingest":
        rb.ingest("grep")
        rb.ingest("vault")
        return
    system, depth = sys.argv[2], sys.argv[3]
    rb.TOP_K = 8 if depth == "native" else 40
    name = f"{system}@{depth}"
    idx = VaultIndex(rb.VAULT, rb.INDEX, stop=rb.STOP) if system == "vault" else None
    from r6cap import _done
    done = _done(name)
    for q in common.questions():
        if q["id"] in done:
            continue
        t = time.time()
        ctx = rb.vault_recall(q["question"], idx) if system == "vault" else rb.grep_recall(q["question"])
        capture(name, q, ctx, time.time() - t)


if __name__ == "__main__":
    main()
