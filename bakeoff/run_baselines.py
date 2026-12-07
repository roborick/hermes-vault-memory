"""The three no-server systems: no memory, plain Markdown + grep, and the vault-memory plugin's index.

  python -m bakeoff.run_baselines ingest <nomem|grep|vault>
  python -m bakeoff.run_baselines ask    <nomem|grep|vault>

nomem  The reader gets an empty context. Measures what the model knows or guesses on its own.
grep   One plain .md file per episode (no front matter, no index, no Obsidian). Recall: search each question
       keyword case-insensitively (ripgrep when installed, else Python), rank files by how many distinct
       keywords they contain, then by total hits; hand the reader the top 8 files' matching lines with 3 lines
       of context, up to 6,000 chars per file.
vault  One Markdown note per episode with front matter, indexed by vault_memory.index.VaultIndex (the
       plugin's SQLite FTS5 index: porter stemming, BM25 with the title weighted 4x). Recall: top 8 notes, the
       6,000-char window of each with the most keyword hits. Same budget as grep.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
import time
from collections import defaultdict
from pathlib import Path

from vault_memory.index import STOP, VaultIndex, keywords

from . import common

TOP_K, PER_FILE = 8, 6000
PLAIN = common.DATA / "plain-md"
VAULT = common.DATA / "vault"
INDEX = common.DATA / "vault-index.sqlite"
RG = shutil.which("rg")


def slug(s: str, n: int = 60) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (s or "").lower()).strip("-")[:n] or "note"


def ingest(system: str) -> None:
    log = common.IngestLog(system)
    if system == "nomem":
        log.save()
        return
    root = PLAIN if system == "grep" else VAULT
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True)
    for ep in common.episodes():  # oldest first, like every other system
        t = time.time()
        if system == "grep":
            (root / f"{ep['n']:04d}.md").write_text(ep["text"] + "\n", encoding="utf-8")
        else:
            title = (ep.get("title") or ep["doc"]).replace('"', "'")
            p = root / "memory" / ep["kind"] / f"{ep['date'][:10]}-{ep['n']:03d}-{slug(title)}.md"
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(f'---\ntitle: "{title}"\ndate: {ep["date"]}\nkind: {ep["kind"]}\nepisode: {ep["n"]}\n---\n\n'
                         f"# {title}\n\n{ep['text']}\n", encoding="utf-8")
        log.add(ep["n"], time.time() - t)
    extra: dict = {}
    if system == "vault":
        if INDEX.exists():
            INDEX.unlink()
        extra["index"] = VaultIndex(VAULT, INDEX).update()
    log.save(config={"top_k": TOP_K, "per_file_chars": PER_FILE, "ripgrep": bool(RG) if system == "grep" else None,
                     "llm": None}, **extra)
    print(system, "wrote", len(log.items), extra)


def _count(term: str) -> dict[str, int]:
    if RG:
        r = subprocess.run([RG, "-i", "-F", "-c", "--", term, str(PLAIN)], capture_output=True, text=True)
        out = {}
        for line in r.stdout.splitlines():
            f, _, n = line.rpartition(":")
            out[f] = int(n)
        return out
    t = term.lower()
    out = {}
    for p in sorted(PLAIN.glob("*.md")):
        n = sum(t in line.lower() for line in p.read_text(encoding="utf-8").splitlines())
        if n:
            out[str(p)] = n
    return out


def _lines(f: str, terms: list[str]) -> str:
    if RG:
        args = [x for t in terms for x in ("-e", t)]
        return subprocess.run([RG, "-i", "-F", "-C", "3", "--no-line-number", *args, "--", f],
                              capture_output=True, text=True).stdout
    lines = Path(f).read_text(encoding="utf-8").splitlines()
    keep = set()
    for i, line in enumerate(lines):
        if any(t.lower() in line.lower() for t in terms):
            keep.update(range(max(0, i - 3), min(len(lines), i + 4)))
    out, prev = [], -2
    for i in sorted(keep):
        if i != prev + 1 and out:
            out.append("--")
        out.append(lines[i])
        prev = i
    return "\n".join(out)


# The user's own name/label is in most questions and most episodes; drop it like a stop word.
STOP = STOP | {common.USER_LABEL.lower(), common.USER_LABEL.lower() + "'s"}


def grep_recall(q: str) -> str:
    ts = keywords(q, STOP)
    distinct, hits = defaultdict(int), defaultdict(int)
    for t in ts:
        for f, n in _count(t).items():
            distinct[f] += 1
            hits[f] += n
    ranked = sorted(distinct, key=lambda f: (-distinct[f], -hits[f], f))[:TOP_K]
    return "\n\n".join(f"### [{i}] {Path(f).name} ({distinct[f]} of {len(ts)} keywords)\n\n{_lines(f, ts)[:PER_FILE]}"
                       for i, f in enumerate(ranked, 1))


def vault_recall(q: str, idx: VaultIndex) -> str:
    hits = idx.search(q, k=TOP_K, chars=PER_FILE)
    return "\n\n".join(f"### [{i}] {h['title']}\nnote: {h['path']} | date: {h['date']} | bm25: {h['score']}\n\n{h['excerpt']}"
                       for i, h in enumerate(hits, 1))


def ask(system: str) -> None:
    p = common.RESULTS / f"{system}_answers.jsonl"
    if p.exists():
        p.unlink()
    idx = VaultIndex(VAULT, INDEX, stop=STOP) if system == "vault" else None
    for q in common.questions():
        t = time.time()
        if system == "grep":
            ctx = grep_recall(q["question"])
        elif system == "vault":
            ctx = vault_recall(q["question"], idx)
        else:
            ctx = ""
        recall = time.time() - t
        rec = common.answer_with_reader(system, q, ctx or "(no memory available)", recall)
        print(f"{q['id']} recall={recall * 1000:.0f}ms ctx={len(ctx)} -> {rec['answer'][:100]}", flush=True)


if __name__ == "__main__":
    cmd, system = sys.argv[1], sys.argv[2]
    assert system in ("nomem", "grep", "vault"), system
    (ingest if cmd == "ingest" else ask)(system)
