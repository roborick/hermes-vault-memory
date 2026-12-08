"""Arms A and B: the control vault and the same notes wrapped as an OKF v0.3 bundle (no LLM, no content changes).

  python build_ab.py

A  data/A/vault  = byte copy of round 6's vault (321 session notes), indexed like today's plugin (frontmatter stripped).
B  data/B/bundle = OKF bundle:
     index.md (root, okf_version "0.3"), log.md (root, newest day first), sessions/index.md, sessions/YYYY/MM/index.md
     sessions/YYYY/MM/<same file name>.md: OKF frontmatter + the original body byte-for-byte, then a `## Links` footer
     (up-link to the month index, plus links to other sessions of the same Kanban task id, if any).
   Frontmatter: type (Chat Session | Kanban Worker Session | Knowledge Note), title, description (deterministic: first
   line of the note's Reason / task body / first user turn, <=160 chars), tags (kind + regex project areas),
   generated {by: process:hermes-vault-exporter, at: <session start, -05:00>}, sources [{id, resource: hermes-session:<id>}].
   SPEC v0.3 has no `timestamp` field (v0.1 used it; v0.2 replaced it with generated.at), so the timestamp goes in generated.at.
"""
from __future__ import annotations

import re
import shutil
from collections import defaultdict
from pathlib import Path

from bakeoff import common
from okfcommon import DATA, R6, area_tags, build_index, parse_vault_note, yq

SRC = R6 / "data" / "vault"
KIND = {"ote": ("Knowledge Note", "note"), "ban": ("Kanban Worker Session", "kanban"), "hat": ("Chat Session", "chat")}


def describe(kind: str, title: str, body: str) -> str:
    m = None
    if kind == "note":
        m = re.search(r"^## Reason\n(.+)$", body, re.M)
    elif kind == "kanban":
        m = re.search(r"^## Body\n(.+)$", body, re.M)
    else:
        m = re.search(r"^\*\*" + re.escape(common.USER_LABEL) + r"\*\* · [\d:]+\n\n\[[\d\- :]+\] (.+)$", body, re.M)
    d = (m.group(1) if m else title).strip()
    d = " ".join(d.split())
    return d[:157] + "..." if len(d) > 160 else d


def main():
    # ---- A: byte copy
    a = DATA / "A" / "vault"
    if a.exists():
        shutil.rmtree(a)
    shutil.copytree(SRC, a)
    print("A index", build_index(a, DATA / "A" / "index.sqlite", full_text=False))

    # ---- B: OKF wrap
    root = DATA / "B" / "bundle"
    if root.exists():
        shutil.rmtree(root)
    notes = []
    for p in sorted(SRC.rglob("*.md")):
        text = p.read_text()
        meta, body = parse_vault_note(text)
        typ, kind = KIND[p.stem.rsplit("_", 1)[0][-3:]]
        rel = Path("sessions") / p.parent.relative_to(SRC / "Sessions") / p.name
        task = re.search(r"Kanban task (t_[0-9a-f]{8})", body[:3000])
        notes.append(dict(src=p, rel=rel, meta=meta, body=body, typ=typ, kind=kind, task=task.group(1) if task else None,
                          title=meta.get("title", p.stem), date=meta["date"], time=meta.get("time", "00:00"),
                          desc=describe(kind, meta.get("title", p.stem), body)))
    by_task = defaultdict(list)
    for n in notes:
        if n["task"]:
            by_task[n["task"]].append(n)
    for n in notes:
        tags = ["hermes-session", n["kind"]] + area_tags(n["title"] + "\n" + n["body"][:3000])
        if n["task"]:
            tags.append(n["task"])
        fm = ["---", f"type: {n['typ']}", f"title: {yq(n['title'])}", f"description: {yq(n['desc'])}",
              f"tags: [{', '.join(tags)}]",
              f"generated: {{ by: \"process:hermes-vault-exporter\", at: \"{n['date']}T{n['time']}:00-05:00\" }}",
              "sources:", "  - id: session", f"    resource: {yq('hermes-session:' + n['meta'].get('session_id', ''))}",
              f"    title: {yq(n['title'])}", f"x-hermes-source: {yq(n['meta'].get('source', ''))}",
              f"x-hermes-messages: {yq(n['meta'].get('messages', ''))}", "---", ""]
        links = ["", "## Links", "", f"* [Sessions of {n['date'][:7]}](index.md) - month index"]
        for o in by_task.get(n["task"], []):
            if o is not n:
                links.append(f"* [{o['title']}](/{o['rel'].as_posix()}) - same Kanban task {n['task']}, {o['date']}")
        out = root / n["rel"]
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text("\n".join(fm) + n["body"].rstrip("\n") + "\n" + "\n".join(links) + "\n")
    # indexes
    months = defaultdict(list)
    for n in notes:
        months[n["rel"].parent].append(n)
    for d, ns in months.items():
        lines = [f"# Sessions {d.name}/{d.parent.name}"] if False else []
        byday = defaultdict(list)
        for n in ns:
            byday[n["date"]].append(n)
        for day in sorted(byday):
            lines += [f"# {day}", ""]
            lines += [f"* [{n['title']}]({n['rel'].name}) - {n['typ']}: {n['desc']}" for n in sorted(byday[day], key=lambda x: x['time'])]
            lines.append("")
        (root / d / "index.md").write_text("\n".join(lines))
    sess_idx = ["# Months", ""] + [f"* [{d.parent.name}-{d.name}]({d.relative_to('sessions').as_posix()}/) - {len(months[d])} sessions"
                                   for d in sorted(months)]
    (root / "sessions" / "index.md").write_text("\n".join(sess_idx) + "\n")
    (root / "index.md").write_text("\n".join([
        "---", 'okf_version: "0.3"', "title: Hermes work history (sessions)",
        "description: " + common.USER_LABEL + "'s Hermes chat, Kanban worker and knowledge-note sessions, Nov 2 - Dec 7 2026, one concept per session.",
        "---", "", "# Sessions", "", "* [Sessions by month](sessions/) - one concept per session, grouped by month and day",
        "", "# History", "", "* [Change log](log.md) - sessions by date, newest first", ""]))
    log = ["# Session Log", ""]
    byday = defaultdict(list)
    for n in notes:
        byday[n["date"]].append(n)
    for day in sorted(byday, reverse=True):
        log += [f"## {day}"] + [f"* **Creation**: [{n['title']}]({n['rel'].as_posix()}) ({n['kind']})" for n in byday[day]] + [""]
    (root / "log.md").write_text("\n".join(log))
    print("B notes", len(notes), "tasks with >1 session", sum(len(v) > 1 for v in by_task.values()))
    print("B index", build_index(root, DATA / "B" / "index.sqlite", full_text=True))


if __name__ == "__main__":
    main()
