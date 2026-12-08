"""Round 3, Mnemoteca: the README's "Other agents" AGENTS.md workflow, replayed turn by turn.

Mnemoteca has no Hermes plugin. Its README tells the agent (via AGENTS.md) to save "a concise fact" with
``mnemoteca add`` after significant decisions or when the user asks it to remember something, and to "store memories
that are relevant to the user and the project" when a session is done. So here THE AGENT DECIDES WHAT TO SAVE:

  after every turn     the agent (Haiku, given the AGENTS.md block, the current time and that turn) returns the
                       facts to ``mnemoteca add`` now (often none)
  at session end       the agent gets the whole session plus what it already saved, and adds anything still missing
  old memory-tool note an explicit "remember this": ``mnemoteca add`` with the note text, no LLM

Ask: ``mnemoteca search -f plain <question>`` (the AGENTS.md search command), then the shared Haiku reader.

  MNEMOTECA_BIN=... MNEMOTECA_HOME=... python -m bakeoff.replay_mnemoteca ingest|ask
"""
from __future__ import annotations

import json
import re
import sys
import time

from . import common
from .adapters import mnemoteca as mt

AGENTS_MD = """## Memory System

- Use `mnemoteca search -f plain [query]` and `mnemoteca search -g -f plain [query]` to search relevant memories. Use this before making decisions or taking actions.
- After significant decisions, use `mnemoteca add "memory content"` to save a concise fact. Also do this if the user explicitly asks you to remember something. Use `mnemoteca add -g "memory content"` for cross-project preferences.
- Delete contradicted memories with `mnemoteca delete [memory id]` after storing updated memories with `mnemoteca add ...` or `mnemoteca add -g ...`.
- Mark critical, always-relevant context as core with `-t core`, but use it sparingly. You can also use other tags with repeated `-t` flags, such as `mnemoteca add "database is sqlite" -t core -t tech-stack`.
- When you are done with a session, store memories that are relevant to the user and the project. This helps you recall important information in future sessions."""

SYSTEM = ("You are Hermes, an AI agent working for {user}. Your AGENTS.md contains these instructions:\n\n"
          + AGENTS_MD + "\n\nYou can only act through the memory commands. Answer with JSON only: "
          '{{"add": ["concise fact", ...]}} (an empty list when nothing should be saved). Each fact must stand on its '
          "own later, so include names, identifiers, numbers and the date when it matters.")
TURN = ("Current time: {now}\nSession: {title}\n\nThe turn that just happened:\n\n{user_label}: {u}\n\nHermes: {a}\n\n"
        "Following your AGENTS.md, what do you save with `mnemoteca add` right now?")
END = ("Current time: {now}\nSession: {title}\n\nThe session is over. Full session:\n\n{session}\n\nMemories you "
       "already saved during this session:\n{saved}\n\nFollowing your AGENTS.md (\"When you are done with a session, "
       "store memories that are relevant to the user and the project\"), what else do you save now?")
STAMP = re.compile(r"^\[(\d{4}-\d\d-\d\d \d\d:\d\d)\]")
MAX_SESSION = 30000


def decide(client, prompt: str, usage: dict) -> list[str]:
    for _attempt in range(3):
        r = client.chat.completions.create(model=common.MODEL, max_tokens=1500, temperature=0, messages=[
            {"role": "system", "content": SYSTEM.format(user=common.USER_LABEL)}, {"role": "user", "content": prompt}])
        usage["calls"] += 1
        u = r.usage
        if u:
            usage["prompt_tokens"] += u.prompt_tokens or 0
            usage["completion_tokens"] += u.completion_tokens or 0
        txt = (r.choices[0].message.content or "").strip()
        m = re.search(r"\{.*\}", txt, re.S)
        try:
            facts = json.loads(m.group(0))["add"] if m else []
            return [str(f).strip() for f in facts if str(f).strip()]
        except (ValueError, KeyError, TypeError):
            usage["bad_json"] += 1
    return []


def ingest():
    items = json.load(open(common.ROOT / "corpus" / "replay_items.json"))
    st_p = common.RESULTS / "mnemoteca_agent_replay_state.json"
    state = json.load(open(st_p)) if st_p.exists() else {"done": 0, "usage": {
        "calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "bad_json": 0, "adds": 0, "note_adds": 0,
        "turn_decisions": 0, "end_decisions": 0, "wall_secs": 0.0}}
    if state["done"] == 0:
        print(mt.run("setup")[-300:], flush=True)
        try:
            mt.run("init", "-n", mt.COLLECTION)
        except RuntimeError as e:
            print("init:", e)
    client = common.llm_client("mnemoteca")
    u = state["usage"]
    log_p = common.RESULTS / "mnemoteca_agent_saves.jsonl"
    for idx in range(state["done"], len(items)):
        t0 = time.time()
        it = items[idx]
        saved: list[str] = []
        if it["type"] == "note":
            mt.run("add", "-n", mt.COLLECTION, it["content"])
            u["note_adds"] += 1
            saved.append(it["content"])
        else:
            title = it.get("title") or it["doc"]
            now = it["date"]
            for t in it["turns"]:
                m = STAMP.match(t["assistant"]) or STAMP.match(t["user"])
                now = m.group(1) if m else now
                facts = decide(client, TURN.format(now=now, title=title, user_label=common.USER_LABEL,
                                                   u=t["user"][:12000], a=t["assistant"][:12000]), u)
                u["turn_decisions"] += 1
                for f in facts:
                    mt.run("add", "-n", mt.COLLECTION, f)
                    saved.append(f)
            session = "\n\n".join(f"{common.USER_LABEL}: {t['user']}\n\nHermes: {t['assistant']}" for t in it["turns"])
            if len(session) > MAX_SESSION:
                session = session[: MAX_SESSION // 3] + "\n\n[... middle of the session omitted ...]\n\n" + \
                    session[-2 * MAX_SESSION // 3:]
            facts = decide(client, END.format(now=now, title=title, session=session,
                                              saved="\n".join(f"- {s}" for s in saved) or "(none)"), u)
            u["end_decisions"] += 1
            for f in facts:
                mt.run("add", "-n", mt.COLLECTION, f)
                saved.append(f)
        u["adds"] += len(saved)
        u["wall_secs"] = round(u["wall_secs"] + time.time() - t0, 1)
        with open(log_p, "a") as f:
            f.write(json.dumps({"idx": idx, "type": it["type"], "saved": saved}) + "\n")
        state["done"] = idx + 1
        json.dump(state, open(st_p, "w"), indent=1)
        print(f"[{idx}] {it['type']:6} saved={len(saved):2} {time.time() - t0:5.1f}s calls={u['calls']}", flush=True)
    stats = json.loads(mt.run("stats", "--format", "json"))
    state["stats"] = stats
    state["store_bytes"] = mt.du(f"{mt.HOME}/data/mnemoteca.db")
    json.dump(state, open(st_p, "w"), indent=1)
    print(json.dumps(state)[:1500])


def ask():
    qs = common.questions()
    system = "mnemoteca_agent"
    ap = common.RESULTS / f"{system}_answers.jsonl"
    done = {json.loads(line)["qid"] for line in open(ap)} if ap.exists() else set()
    for q in qs:
        if q["id"] in done:
            continue
        t = time.time()
        ctx = mt.run("search", "-n", mt.COLLECTION, "-f", "plain", q["question"])
        common.answer_with_reader(system, q, ctx or "(no memory available)", time.time() - t)
        print(q["id"], len(ctx), flush=True)


if __name__ == "__main__":
    {"ingest": ingest, "ask": ask}[sys.argv[1]]()
