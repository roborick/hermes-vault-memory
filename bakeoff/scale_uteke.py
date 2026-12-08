"""Round-5 scale test for Uteke: turn the first N filler rows into a JSONL file for `uteke import`.

    python -m bakeoff.scale_uteke <filler.jsonl> --rows N --out <rows.jsonl>

Same unit as the YantrikDB scale test: one memory per filler memory and one per turn of a filler session. The
real corpus stays exactly as the per-turn MCP replay stored it (a copy of the uteke-remember store); the filler goes
in through Uteke's own batch path (`uteke import`, vectors computed during the import, same local model).
"""
from __future__ import annotations

import argparse
import json


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("filler")
    ap.add_argument("--rows", type=int, required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    n = recs = 0
    with open(a.filler) as f, open(a.out, "w") as o:
        for line in f:
            if n >= a.rows:
                break
            r = json.loads(line)
            for _role, txt in r["turns"]:
                o.write(json.dumps({"content": txt, "tags": ["scale-filler"], "source": "scale-filler"}) + "\n")
                recs += 1
            n += 1
    print(json.dumps({"filler_rows": n, "records": recs}))


if __name__ == "__main__":
    main()
