"""Build a bake-off corpus from your own Hermes history (read-only on state.db and the notes folder).

  python -m bakeoff.build_corpus --state-db ~/.hermes/state.db [--notes-dir DIR] [--days 30] \
      [--chat-tokens 3200] [--kanban-budget 110000] [--note-tokens 1500] [--max-notes 200] [--seed 1]
  python -m bakeoff.build_corpus --sample         # copy the tiny synthetic corpus shipped in bakeoff/sample/

Selection (what the published run used; tune for your history):
- chat: every top-level chat session (any source except kanban/cron/subagent/oneshot/tool) in the window,
  head+tail cut to --chat-tokens;
- kanban: the latest finished run per task title (must contain a complete/block/review outcome), condensed
  to the brief plus the outcome calls, sampled up to --kanban-budget tokens;
- notes: up to --max-notes Markdown files from --notes-dir (e.g. a memory provider's export or your vault),
  newest half plus a random half, cut to --note-tokens.
Every transcript goes through the same scrubber as the vault-memory plugin (injected memory blocks, plugin
context, base64, compaction summaries and credential-looking strings are removed).

Output in $BAKEOFF_DIR/corpus: episodes.jsonl (ingest units of <= 2000 tokens, oldest first) and stats.json.
The corpus is YOUR history: keep the run directory private.
"""
from __future__ import annotations

import argparse
import json
import random
import re
import shutil
import time
from pathlib import Path

from vault_memory import sessions as hs
from vault_memory.scrub import Scrubber

from . import common

MSG_SPLIT = re.compile(r"\n\n(?=\[\d{4}-\d\d-\d\d \d\d:\d\d\] )")
OUTCOME = re.compile(r"\[kanban_(complete|block|request_review)\]")


def ntok(s: str) -> int:
    try:
        import tiktoken

        return len(tiktoken.get_encoding("cl100k_base").encode(s, disallowed_special=()))
    except Exception:  # tiktoken not installed: ~4 chars per token
        return len(s) // 4


def cut(text: str, limit: int) -> str:
    """Keep head and tail when a text is longer than `limit` tokens (character approximation)."""
    if ntok(text) <= limit:
        return text
    chars = limit * 4
    h = int(chars * 0.45)
    return text[:h] + "\n[... middle of session omitted for sample size ...]\n" + text[-(chars - h):]


def load_sessions(db: Path, since: float) -> list[dict]:
    con = hs.connect(db)
    scrubber = Scrubber()
    out = []
    try:
        for s in hs.list_sessions(con, since, exclude_sources=("cron", "subagent", "oneshot", "tool")):
            turns = hs.messages(con, s["id"], s["source"], scrubber, user_label=common.USER_LABEL)
            parts = [f"[{time.strftime('%Y-%m-%d %H:%M', time.localtime(ts))}] {who}: {text}" for ts, who, text in turns]
            if parts:
                out.append({"id": s["id"], "kind": "kanban" if s["source"] == "kanban" else "chat",
                            "source": s["source"], "ts": s["started_at"], "title": s.get("title") or "",
                            "text": "\n\n".join(parts)})
    finally:
        con.close()
    return out


def load_notes(d: Path) -> list[dict]:
    scrubber = Scrubber()
    out = []
    for p in sorted(d.rglob("*.md")):
        if any(part.startswith(".") for part in p.relative_to(d).parts):
            continue
        raw = p.read_text(errors="ignore")
        body = re.sub(r"^---\n.*?\n---\n", "", raw, flags=re.S)
        rel = p.relative_to(d).as_posix()
        out.append({"id": rel, "kind": "note", "source": "notes", "ts": p.stat().st_mtime, "title": p.stem,
                    "text": scrubber(f"Knowledge note: {rel}\n" + body)})
    return out


def select(sessions: list[dict], notes: list[dict], a) -> list[dict]:
    rnd = random.Random(a.seed)
    chat = [dict(r, text=cut(r["text"], a.chat_tokens)) for r in sessions if r["kind"] == "chat"]
    by_title: dict[str, dict] = {}
    for r in sessions:
        if r["kind"] == "kanban" and OUTCOME.search(r["text"]):
            by_title[re.sub(r"\s#\d+$", "", r["title"].strip())] = r  # latest run wins (ts order)
    kan = []
    for key, r in by_title.items():
        msgs = MSG_SPLIT.split(r["text"])
        outcome = [m for m in msgs[1:] if re.search(r"\[kanban_(complete|block|request_review|comment)\]", m)]
        parts = [cut(msgs[0], 900)] + [cut(m, 700) for m in outcome[-3:]]
        if len(msgs) > 1 and msgs[-1] not in outcome[-3:]:
            parts.append(cut(msgs[-1], 700))
        kan.append(dict(r, text=f"Kanban worker session: {key}\n\n" + "\n\n".join(parts)))
    rnd.shuffle(kan)
    kan_keep, tot = [], 0
    for r in kan:
        t = ntok(r["text"])
        if tot + t <= a.kanban_budget:
            kan_keep.append(r)
            tot += t
    notes = sorted(notes, key=lambda r: -r["ts"])
    half = a.max_notes // 2
    picked = notes[:half] + rnd.sample(notes[half:], min(len(notes[half:]), a.max_notes - half))
    picked = [dict(r, text=cut(r["text"], a.note_tokens)) for r in picked]
    return sorted(chat + kan_keep + picked, key=lambda r: r["ts"])


def write_episodes(docs: list[dict]) -> dict:
    common.ensure_dirs()
    eps = []
    for r in docs:
        r["date"] = time.strftime("%Y-%m-%d %H:%M", time.localtime(r["ts"]))
        pieces = MSG_SPLIT.split(r["text"]) if r["kind"] != "note" else [r["text"]]
        buf = ""
        for p in pieces:
            if buf and ntok(buf + p) > 2000:
                eps.append((r, buf))
                buf = ""
            buf += ("\n\n" if buf else "") + p
        if buf:
            eps.append((r, buf))
    with open(common.CORPUS / "episodes.jsonl", "w", encoding="utf-8") as f:
        for i, (r, body) in enumerate(eps):
            text = f"[{r['kind']} {r['id']} | {r['date']}] {r['title'][:120]}\n" + body
            f.write(json.dumps({"n": i, "doc": r["id"], "kind": r["kind"], "ts": r["ts"], "date": r["date"],
                                "title": r["title"], "text": text, "tokens": ntok(text)}) + "\n")
    stats: dict = {k: {"docs": sum(1 for r in docs if r["kind"] == k),
                 "tokens": sum(ntok(r["text"]) for r in docs if r["kind"] == k)} for k in ("chat", "kanban", "note")}
    stats["episodes"] = len(eps)
    stats["episode_tokens"] = sum(ntok(b) for _, b in eps)
    json.dump(stats, open(common.CORPUS / "stats.json", "w"), indent=1)
    return stats


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--sample", action="store_true", help="use the synthetic sample corpus + questions")
    p.add_argument("--state-db", type=Path, default=Path("~/.hermes/state.db"))
    p.add_argument("--notes-dir", type=Path, default=None)
    p.add_argument("--days", type=float, default=30)
    p.add_argument("--chat-tokens", type=int, default=3200)
    p.add_argument("--kanban-budget", type=int, default=110_000)
    p.add_argument("--note-tokens", type=int, default=1500)
    p.add_argument("--max-notes", type=int, default=200)
    p.add_argument("--seed", type=int, default=1)
    a = p.parse_args(argv)
    common.ensure_dirs()
    if a.sample:
        shutil.copy(common.SAMPLE / "episodes.jsonl", common.CORPUS / "episodes.jsonl")
        from .freeze import freeze

        freeze(common.SAMPLE / "questions.json")
        print(f"sample corpus copied to {common.CORPUS}")
        return
    sessions = load_sessions(a.state_db.expanduser(), time.time() - a.days * 86400)
    notes = load_notes(a.notes_dir.expanduser()) if a.notes_dir else []
    print(json.dumps(write_episodes(select(sessions, notes, a)), indent=1))
    print("Now write your questions (see bakeoff/README.md) and freeze them: python -m bakeoff.freeze questions.json")


if __name__ == "__main__":
    main()
