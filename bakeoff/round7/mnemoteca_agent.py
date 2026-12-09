"""Round 7, Mnemoteca in its intended agent-driven mode, with an explicit UPDATE step.

Same replay as round 3 (bakeoff/replay_mnemoteca.py: Haiku decides after every turn and at session end, notes are
an explicit "remember this"), with two changes the round 7 request asked for:

  * before each decision the agent runs ``mnemoteca search`` (its AGENTS.md says to search before deciding), so it
    sees the existing memories, with their ids, that relate to the turn (no LLM; top 5);
  * the agent can answer {"add": [...], "update": [{"id": n, "text": "..."}], "delete": [n, ...]}; updates go through
    Mnemoteca's own strict ``mnemoteca update <id> <text>`` (v0.3.4), deletes through ``mnemoteca delete <id>``.
    One line is added to the README's AGENTS.md block, marked below, telling the agent to update rather than
    duplicate when a memory changes.

Ask (categories 1-3): the agent first decides which searches to run (0-3 queries, one Haiku call), the results of
those searches are the context. native = Mnemoteca's default --limit 3 per query; pad = --limit 20 (cut to 33k later).

  MNEMOTECA_BIN=... MNEMOTECA_HOME=... python -m bakeoff.round7.mnemoteca_agent ingest|ask
"""
from __future__ import annotations

import json
import re
import sys
import time

from .. import common
from ..adapters import mnemoteca as mt

COLL = "agent"
AGENTS_MD = """## Memory System

- Use `mnemoteca search -f plain [query]` and `mnemoteca search -g -f plain [query]` to search relevant memories. Use this before making decisions or taking actions.
- After significant decisions, use `mnemoteca add "memory content"` to save a concise fact. Also do this if the user explicitly asks you to remember something. Use `mnemoteca add -g "memory content"` for cross-project preferences.
- Delete contradicted memories with `mnemoteca delete [memory id]` after storing updated memories with `mnemoteca add ...` or `mnemoteca add -g ...`.
- Mark critical, always-relevant context as core with `-t core`, but use it sparingly. You can also use other tags with repeated `-t` flags, such as `mnemoteca add "database is sqlite" -t core -t tech-stack`.
- When you are done with a session, store memories that are relevant to the user and the project. This helps you recall important information in future sessions.
- When something you already remember changes (a decision, preference, rule or fact is replaced or corrected), use `mnemoteca update [memory id] "new content"` on the existing memory instead of adding a duplicate."""  # last line: round 7 addition

SYSTEM = ("You are Hermes, an AI agent working for {user}. Your AGENTS.md contains these instructions:\n\n"
          + AGENTS_MD + "\n\nYou can only act through the memory commands. Answer with JSON only: "
          '{{"add": ["concise fact", ...], "update": [{{"id": 12, "text": "new content"}}], "delete": [ids]}} '
          "(empty lists when nothing should change). Each fact must stand on its own later, so include names, "
          "identifiers, numbers and the date when it matters.")
TURN = ("Current time: {now}\nSession: {title}\n\nYour search for related memories returned:\n{related}\n\n"
        "The turn that just happened:\n\n{user_label}: {u}\n\nHermes: {a}\n\n"
        "Following your AGENTS.md, what do you add, update or delete right now?")
END = ("Current time: {now}\nSession: {title}\n\nThe session is over. Full session:\n\n{session}\n\nMemories you "
       "already saved or updated during this session:\n{saved}\n\nYour search for related memories returned:\n{related}"
       "\n\nFollowing your AGENTS.md, what else do you add, update or delete now?")
ASK_SYS = ("You are Hermes, an AI agent working for {user}. Your AGENTS.md contains these instructions:\n\n" + AGENTS_MD +
           "\n\n{user} just made a request. Before deciding, choose the memory searches to run (0 to 3 short queries). "
           'Answer with JSON only: {{"search": ["query", ...]}}')
STAMP = re.compile(r"^\[(\d{4}-\d\d-\d\d \d\d:\d\d)\]")
MAX_SESSION = 30000


def related(text: str, k: int = 5) -> str:
    try:
        j = json.loads(mt.run("search", "-n", COLL, "-f", "json", "--limit", str(k), text[:400]))
    except (RuntimeError, ValueError):
        return "(none)"
    rows = [f"[id {r['document_id']}] {r['content'][:600]}" for r in j.get("results") or []]
    return "\n".join(rows) or "(none)"


def llm_json(client, system, prompt, usage, key):
    for _ in range(3):
        r = client.chat.completions.create(model=common.MODEL, max_tokens=1500, temperature=0, messages=[
            {"role": "system", "content": system}, {"role": "user", "content": prompt}])
        usage["calls"] += 1
        if r.usage:
            usage["prompt_tokens"] += r.usage.prompt_tokens or 0
            usage["completion_tokens"] += r.usage.completion_tokens or 0
        txt = (r.choices[0].message.content or "").strip()
        m = re.search(r"\{.*\}", txt, re.S)
        try:
            j = json.loads(m.group(0)) if m else {}
            if isinstance(j, dict):
                return j
        except ValueError:
            pass
        usage["bad_json"] += 1
    return {}


def apply(j: dict, u: dict, saved: list, log: list):
    for f in j.get("add") or []:
        f = str(f).strip()
        if f:
            mt.run("add", "-n", COLL, f)
            u["adds"] += 1
            saved.append(f)
            log.append({"op": "add", "text": f})
    for up in j.get("update") or []:
        try:
            did, txt = int(up["id"]), str(up["text"]).strip()
            mt.run("update", "-n", COLL, str(did), txt)
            u["updates"] += 1
            saved.append(f"(updated {did}) {txt}")
            log.append({"op": "update", "id": did, "text": txt})
        except (KeyError, TypeError, ValueError, RuntimeError) as e:
            u["update_errors"] += 1
            log.append({"op": "update_error", "arg": str(up)[:200], "err": str(e)[:200]})
    for did in j.get("delete") or []:
        try:
            mt.run("delete", str(int(did)))
            u["deletes"] += 1
            log.append({"op": "delete", "id": int(did)})
        except (TypeError, ValueError, RuntimeError) as e:
            u["delete_errors"] += 1
            log.append({"op": "delete_error", "arg": str(did)[:50], "err": str(e)[:200]})


def ingest():
    items = json.load(open(common.ROOT / "corpus" / "replay_items.json"))
    st_p = common.RESULTS / "mnemoteca_r7agent_state.json"
    state = json.load(open(st_p)) if st_p.exists() else {"done": 0, "usage": {
        "calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "bad_json": 0, "adds": 0, "note_adds": 0,
        "updates": 0, "deletes": 0, "update_errors": 0, "delete_errors": 0, "turn_decisions": 0,
        "end_decisions": 0, "wall_secs": 0.0}}
    if state["done"] == 0:
        try:
            mt.run("init", "-n", COLL)
        except RuntimeError as e:
            print("init:", e)
    client = common.llm_client("mnemoteca-r7")
    u = state["usage"]
    sysmsg = SYSTEM.format(user=common.USER_LABEL)
    log_p = common.RESULTS / "mnemoteca_r7agent_ops.jsonl"
    for idx in range(state["done"], len(items)):
        t0 = time.time()
        it = items[idx]
        saved: list[str] = []
        log: list[dict] = []
        if it["type"] == "note":  # an explicit "remember this" (old memory tool): add as is, no LLM
            mt.run("add", "-n", COLL, it["content"])
            u["note_adds"] += 1
            log.append({"op": "note_add"})
        else:
            title = it.get("title") or it["doc"]
            now = it["date"]
            for t in it["turns"]:
                m = STAMP.match(t["assistant"]) or STAMP.match(t["user"])
                now = m.group(1) if m else now
                rel = related(t["user"] + "\n" + t["assistant"][:300])
                j = llm_json(client, sysmsg, TURN.format(now=now, title=title, related=rel,
                                                         user_label=common.USER_LABEL, u=t["user"][:12000],
                                                         a=t["assistant"][:12000]), u, "turn")
                u["turn_decisions"] += 1
                apply(j, u, saved, log)
            session = "\n\n".join(f"{common.USER_LABEL}: {t['user']}\n\nHermes: {t['assistant']}" for t in it["turns"])
            if len(session) > MAX_SESSION:
                session = session[: MAX_SESSION // 3] + "\n\n[... middle of the session omitted ...]\n\n" + \
                    session[-2 * MAX_SESSION // 3:]
            j = llm_json(client, sysmsg, END.format(now=now, title=title, session=session,
                                                    saved="\n".join(f"- {s}" for s in saved) or "(none)",
                                                    related=related(title + "\n" + session[:300])), u, "end")
            u["end_decisions"] += 1
            apply(j, u, saved, log)
        u["wall_secs"] = round(u["wall_secs"] + time.time() - t0, 1)
        with open(log_p, "a") as f:
            f.write(json.dumps({"idx": idx, "type": it["type"], "ops": log}, ensure_ascii=False) + "\n")
        state["done"] = idx + 1
        json.dump(state, open(st_p, "w"), indent=1)
        print(f"[{idx}] {it['type']:6} ops={len(log):2} {time.time() - t0:5.1f}s calls={u['calls']} "
              f"upd={u['updates']}", flush=True)
    state["stats"] = mt.run("stats", "-f", "plain")[-800:]
    state["store_bytes"] = mt.du(f"{mt.HOME}/data/mnemoteca.db")
    json.dump(state, open(st_p, "w"), indent=1)
    print(json.dumps(state)[:1500])


def ask():
    """The agent decides what to search (0-3 queries) for each round 7 situation; the search output is the context.
    Writes data/ctx/mnemoteca-agent@{native,pad}.jsonl for round7/read.py (same reader and judge as every system)."""
    from .. import common as c
    usage = {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "bad_json": 0}
    client = c.llm_client("mnemoteca-r7-ask")
    outs = {d: open(c.DATA / "ctx" / f"mnemoteca-agent@{d}.jsonl", "w") for d in ("native", "pad")}
    for q in c.questions():
        t = time.time()
        j = llm_json(client, ASK_SYS.format(user=c.USER_LABEL), f"Request: {q['question']}", usage, "ask")
        queries = [str(x) for x in (j.get("search") or [])][:3]
        for depth, lim in (("native", 3), ("pad", 20)):
            parts = []
            for qq in queries:
                parts.append(f"$ mnemoteca search -f plain --limit {lim} {json.dumps(qq)}\n" +
                             mt.run("search", "-n", COLL, "-f", "plain", "--limit", str(lim), qq))
            ctx = "\n\n".join(parts) or "(the agent chose not to search)"
            outs[depth].write(json.dumps({"system": f"mnemoteca-agent@{depth}", "qid": q["id"], "queries": queries,
                                          "recall_secs": round(time.time() - t, 2), "context_chars": len(ctx),
                                          "context": ctx}) + "\n")
            outs[depth].flush()
        print(q["id"], queries, flush=True)
    for f in outs.values():
        f.close()
    json.dump(usage, open(c.RESULTS / "mnemoteca_r7agent_ask_usage.json", "w"), indent=1)


if __name__ == "__main__":
    {"ingest": ingest, "ask": ask}[sys.argv[1]]()
