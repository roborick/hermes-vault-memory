"""Freeze a question file against the current corpus, before any system runs.

  python -m bakeoff.freeze my_questions.json

Input: {"questions": [{"id": "P01", "category": "policy|decision|kanban|changed|abstain", "question": "...",
"gold": "..."}]}. Abstain questions (category "abstain") have no answer in the corpus; their gold says so.
Writes $BAKEOFF_DIR/corpus/questions_frozen.json with the episodes' sha256 and prints both hashes. Re-check
the hashes in your write-up so readers can tell the questions were not tuned after seeing results.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import sys
from pathlib import Path

from . import common

CATEGORIES = {"policy", "decision", "kanban", "changed", "abstain"}


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def freeze(src: Path) -> dict:
    data = json.load(open(src, encoding="utf-8"))
    qs = data["questions"]
    ids = [q["id"] for q in qs]
    assert len(ids) == len(set(ids)), "duplicate question ids"
    for q in qs:
        q.setdefault("gold", q.pop("truth", ""))
        assert q["category"] in CATEGORIES, f"{q['id']}: unknown category {q['category']!r}"
        assert q["question"].strip() and q["gold"].strip(), f"{q['id']}: empty question or gold"
    out = {"frozen_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
           "corpus_episodes_sha256": sha(common.CORPUS / "episodes.jsonl"), "questions": qs}
    p = common.CORPUS / "questions_frozen.json"
    json.dump(out, open(p, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print(f"froze {len(qs)} questions; episodes sha256 {out['corpus_episodes_sha256'][:12]}…, questions sha256 {sha(p)[:12]}…")
    return out


if __name__ == "__main__":
    freeze(Path(sys.argv[1]))
