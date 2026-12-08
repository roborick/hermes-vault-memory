"""Shared helpers for round 6b (markdown vault vs OKF bundle).

Retrieval is held fixed for every BM25 arm: vault_memory.index.VaultIndex (SQLite FTS5, porter, BM25 with title x4),
top 40 notes, the 6,000-char best keyword window of each, rendered in the same `### [i] title / note: ... | date | bm25`
shape as round 6's vault@pad capture. The reader then sees the first 8,000 or 33,000 chars (round 6 budgets).

The only difference for OKF arms: an OKF consumer sees the whole document, so the indexed and shown text is the full
file (frontmatter + body), and OKF reserved files (index.md, log.md) are not indexed (spec section 3.1: consumers MUST NOT
treat them as concepts). Arm A (control) keeps today's vault behaviour (frontmatter stripped, as the plugin does).
"""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path

import vault_memory.index as vi
from bakeoff import common
from vault_memory.index import VaultIndex

B6 = Path(os.environ.get("B6", "."))
R6 = Path(os.environ.get("R6", "../bakeoff-r6"))
DATA = B6 / "data"
CTX = DATA / "ctx"
TOP_K, PER_FILE = 40, 6000
RESERVED_GLOBS = ("index.md", "*/index.md", "log.md", "*/log.md")

# same stop list as round 6 (run_baselines.STOP = index STOP + the user's label)
STOP = vi.STOP | {common.USER_LABEL.lower(), common.USER_LABEL.lower() + "'s"}

# Deterministic project-area tags, from title + first 3,000 body chars (no LLM). The run used the user's own project
# names here; the published copy reads them from a private JSON file ({"tag": "regex", ...}), see areas.example.json.
AREAS = [(t, rx) for t, rx in json.load(open(os.environ.get("R6B_AREAS", Path(__file__).with_name("areas.example.json")))).items()]


def parse_vault_note(text: str) -> tuple[dict, str]:
    meta, body = {}, text
    if text.startswith("---\n"):
        end = text.find("\n---", 4)
        for line in text[4:end].splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip().strip('"')
        body = text[end + 4:].lstrip("-").lstrip("\n")
    return meta, body


def area_tags(text: str) -> list[str]:
    low = text.lower()
    return [t for t, rx in AREAS if re.search(rx, low)]


def yq(s: str) -> str:
    """YAML double-quoted scalar."""
    return json.dumps(s, ensure_ascii=False)


# ---------------------------------------------------------------- indexing ----------------------------------------
def _parse_full(text: str, fallback_title: str):
    """OKF consumer view: index/show the whole file; title from frontmatter, date from generated.at."""
    meta, _ = _orig(text, fallback_title)
    m = re.search(r"generated:\s*\{[^}]*\bat:\s*\"?(\d{4}-\d{2}-\d{2})", text)
    if m:
        meta["date"] = m.group(1)
    return meta, text


_orig = vi.parse_note


def build_index(root: Path, db: Path, full_text: bool) -> dict:
    if db.exists():
        db.unlink()
    for ext in ("-wal", "-shm"):
        p = Path(str(db) + ext)
        if p.exists():
            p.unlink()
    vi.parse_note = _parse_full if full_text else _orig
    try:
        globs = RESERVED_GLOBS if full_text else ()
        return VaultIndex(root, db, exclude_globs=globs, stop=STOP).update()
    finally:
        vi.parse_note = _orig


def recall(idx: VaultIndex, q: str, k: int = TOP_K) -> str:
    hits = idx.search(q, k=k, chars=PER_FILE)
    return "\n\n".join(f"### [{i}] {h['title']}\nnote: {h['path']} | date: {h['date']} | bm25: {h['score']}\n\n{h['excerpt']}"
                       for i, h in enumerate(hits, 1))


def questions() -> list[dict]:
    qs = json.load(open(B6 / "corpus" / "questions_frozen.json"))["questions"]
    for q in qs:
        q.setdefault("gold", q.get("truth", ""))
    return qs


def capture(system: str, idx: VaultIndex | None, fn=None) -> None:
    """Write data/ctx/<system>@pad.jsonl: the full top-40 context per question (cut later to 8k / 33k)."""
    CTX.mkdir(parents=True, exist_ok=True)
    out = CTX / f"{system}@pad.jsonl"
    with open(out, "w") as f:
        for q in questions():
            t = time.time()
            ctx = fn(q["question"]) if fn else recall(idx, q["question"])
            secs = time.time() - t
            f.write(json.dumps({"system": system, "qid": q["id"], "recall_secs": round(secs, 4),
                                "context_chars": len(ctx), "context": ctx}, ensure_ascii=False) + "\n")
    print("captured", system, out)
