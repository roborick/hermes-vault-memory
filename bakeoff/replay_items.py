"""Round 3: turn the frozen corpus (corpus/episodes.jsonl) into replay items, oldest first.

    python -m bakeoff.replay_items            # writes BAKEOFF_DIR/corpus/replay_items.json

One item per session or note:
  {"type": "chat"|"kanban", "doc", "ts", "date", "title", "turns": [{"user", "assistant"}, ...]}
  {"type": "note", "doc", "ts", "date", "content"}

Episodes of the same session (long sessions were split into parts) are joined in corpus order. Message lines look
like "[YYYY-MM-DD HH:MM] <BAKEOFF_USER_LABEL>: ..." / "... Hermes: ..." / "... Kanban dispatcher: ..." (user side). Every Hermes message is one turn; the user-side
messages since the previous Hermes message (or "(continued)" if none) are that turn's user side. A Kanban session starts with the task brief on the user side. Each message keeps its
own "[date]" prefix, so every system sees when it was said.
"""
import json
import re

from . import common

MSG = re.compile(rf"^\[(\d{{4}}-\d\d-\d\d \d\d:\d\d)\] ({re.escape(common.USER_LABEL)}|Hermes|Kanban dispatcher): ", re.M)


def _messages(body):
    marks = list(MSG.finditer(body))
    head = body[:marks[0].start()] if marks else body
    out = []
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(body)
        out.append((m.group(2), m.group(1), body[m.end():end].strip()))
    return head.strip(), out


def build(episodes):
    groups, order = {}, []
    for e in episodes:
        if e["doc"] not in groups:
            groups[e["doc"]] = []
            order.append(e["doc"])
        groups[e["doc"]].append(e)
    items = []
    for doc in order:
        eps = groups[doc]
        first = eps[0]
        bodies = [e["text"].split("\n", 1)[1] if "\n" in e["text"] else "" for e in eps]
        if first["kind"] == "note":
            items.append({"type": "note", "doc": doc, "ts": first["ts"], "date": first["date"],
                          "content": f"[{first['date']}] " + "\n".join(bodies)})
            continue
        _, msgs = _messages("\n\n".join(bodies))
        turns, pending = [], []
        if first["kind"] == "kanban":
            pending = [f"[{first['date']}] Kanban worker session. Task brief: {first['title']}"]
        for who, date, text in msgs:
            line = f"[{date}] {text}"
            if who != "Hermes":  # the user, or the Kanban dispatcher speaking on the user side
                pending.append(line)
            else:
                turns.append({"user": "\n\n".join(pending) or "(continued)", "assistant": line})
                pending = []
        if pending:
            turns.append({"user": "\n\n".join(pending), "assistant": "(no reply recorded)"})
        items.append({"type": first["kind"], "doc": doc, "ts": first["ts"], "date": first["date"],
                      "title": first["title"], "turns": turns})
    items.sort(key=lambda x: x["ts"])
    return items


if __name__ == "__main__":
    root = common.ROOT
    eps = [json.loads(line) for line in open(root / "corpus" / "episodes.jsonl")]
    items = build(eps)
    json.dump(items, open(root / "corpus" / "replay_items.json", "w"), indent=0)
    print(f"{len(items)} items, {sum(len(i.get('turns', [])) for i in items)} turns")
