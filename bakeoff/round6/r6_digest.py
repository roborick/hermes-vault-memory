"""Item 8: digest arm. Writes one dated daily-digest note per corpus day, the way the live nightly cron
(f79d9217c645 "Vault nightly digest") does, then the vault is re-run on the 7 changed-fact questions.

  python r6_digest.py <vault_dir> <out_daily_dir>

Material per day mirrors ~/.hermes/scripts/vault_digest_material.py (title, source, Kanban outcome lines, first 3 user
asks for chats, final Hermes reply when there is no outcome; capped at 70k chars). The writer prompt is the live cron's
format section (Done / Decided / Still open / Tomorrow) minus the file-tool and PARA instructions, which don't apply
here. Writer = the same Haiku as the reader, via the round-6 proxy. The writer never sees the questions.
"""
import os
import json
import re
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from bakeoff import common

CAP = 70000
PROMPT = """You write the user's nightly work digest into their Obsidian vault. The material below lists one day's Hermes chat and Kanban sessions (America/New_York day), with Kanban outcome summaries.

Format (plain language, short bullets, no filler, keep exact identifiers like PR numbers, SHAs, task ids, versions):
---
date: {day}
type: daily-digest
tags: [hermes/daily]
---
# <Weekday, Month D>
## Done
- grouped by area/project, e.g. **<client A>**, **<client B>**, **Hermes**, **Personal** (the live prompt names the real projects); each bullet one outcome
## Decided
- decisions the user made or approved
## Still open
- blocked/waiting items and what they wait on (who/what)
## Tomorrow
- at most 3 suggested next actions

Do not include secrets, passwords or tokens. Output only the note (starting with the --- front matter).

MATERIAL:
{material}"""

USER = os.environ.get("CORPUS_USER_NAME", "User")  # speaker label used in the private corpus
HDR = re.compile(r"^\*\*(" + re.escape(USER) + r"|Hermes|Kanban dispatcher)\*\* · ", re.M)


def parse(p: Path):
    t = p.read_text(errors="replace")
    fm, body = t.split("\n---\n", 1) if t.startswith("---\n") else ("", t)
    meta = dict(re.findall(r"^(\w+): ?\"?(.*?)\"?$", fm, re.M))
    turns = []
    parts = HDR.split(body)
    for i in range(1, len(parts) - 1, 2):
        turns.append((parts[i], parts[i + 1].split("\n", 1)[1].strip() if "\n" in parts[i + 1] else ""))
    return meta, turns


def material(day, notes):
    chat = [n for n in notes if n[0].get("source") != "kanban" and "kanban" not in n[0].get("session_id", "")]
    kan = [n for n in notes if n not in chat]
    out = [f"# Hermes activity for {day} (ET): {len(chat)} chat sessions, {len(kan)} Kanban worker sessions", ""]
    for meta, turns in chat + kan:
        title = " ".join((meta.get("title") or "").split())[:120]
        is_kan = (meta, turns) in kan
        out.append(f"## [{'kanban' if is_kan else meta.get('source', 'cli')}] {title}")
        outcomes = [x for _, x in turns if "[kanban_" in x or "kanban_complete" in x or "kanban_block" in x]
        for o in outcomes[-3:]:
            i = max(o.find("[kanban_"), 0)
            out.append("outcome: " + " ".join(o[i:].split())[:1500])
        if not is_kan:
            for a in [x for w, x in turns if w == USER][:3]:
                out.append("User asked: " + " ".join(a.split())[:300])
        last = next((x for w, x in reversed(turns) if w == "Hermes"), "")
        if last and not outcomes:
            out.append("final reply: " + " ".join(last.split())[:900])
        out.append("")
    text = "\n".join(out)
    return text[:CAP]


def main():
    vault, outdir = Path(sys.argv[1]), Path(sys.argv[2])
    outdir.mkdir(parents=True, exist_ok=True)
    byday = defaultdict(list)
    for p in sorted(vault.rglob("*.md")):
        meta, turns = parse(p)
        if meta.get("date"):
            byday[meta["date"]].append((meta, turns))
    days = sorted(byday)
    print(len(days), "days", days[0], "->", days[-1], flush=True)
    stats = []

    def run(day):
        dst = outdir / f"{day}.md"
        if dst.exists():
            return
        mat = material(day, byday[day])
        for attempt in range(4):
            try:
                r = common.llm_client("r6-digest").chat.completions.create(
                    model=common.MODEL, max_tokens=2500,
                    messages=[{"role": "user", "content": PROMPT.format(day=day, material=mat)}])
                txt = (r.choices[0].message.content or "").strip()
                if txt:
                    break
            except Exception as ex:  # noqa: BLE001 - retried; final failure recorded in the note
                txt = ""
                print(day, "retry", attempt, ex, flush=True)
        dst.write_text(txt + "\n")
        stats.append((day, len(mat), len(txt)))
        print(day, "material", len(mat), "digest", len(txt), flush=True)

    with ThreadPoolExecutor(4) as ex:
        list(ex.map(run, days))
    json.dump(sorted(stats), open(outdir.parent / "digest_stats.json", "w"))


if __name__ == "__main__":
    main()
