"""Round 9: what a new chat gets from Brutha's primer, with playbooks loaded on demand.

  BRUTHA_ARM=brutha-char BAKEOFF_DIR=<harness dir> python -I -m bakeoff.round9.primer_cap <brutha-mcp wrapper> <system>

Per question, one new chat: primer() first (Brutha: "Call this FIRST, every session"), which returns the session
context, the default Character and its playbook manifest. The primer tells the agent to call character_playbook_get
when the task matches a playbook's when_to_use trigger, so the agent model (the round's reader model, Claude Haiku
5.5) reads the primer and the request and names the playbooks to load (ROUTER, frozen before any arm ran). Those are
fetched with character_playbook_get.

By-hand bridge (reported): the v1.0.3 primer lists playbook titles but not their playbook_slug, which
character_playbook_get requires, and its error reply does not list the valid slugs. The only tool that returns slugs,
character_playbook_list (ADMIN, via brutha_tool_call), returns the full text of every playbook (12.7k chars here),
which would defeat on-demand loading. So the harness calls it once per run, outside the timed and counted chat, and
maps the titles the agent chose to slugs. The captured context is primer text + loaded playbooks; timings are recorded
for each step. Writes $BAKEOFF_DIR/data/ctx/<system>.jsonl (resume-safe), same record shape as round 6's r6cap.
"""
import json
import re
import sys
import time

from bakeoff import common
from bakeoff.adapters.agentsview import MCP

ROUTER = """You are Hermes, starting a new chat. Your memory system's primer returned the session context below. It \
lists playbooks with when_to_use triggers and tells you to load a playbook whenever the current request matches \
its trigger.

<primer>
{primer}
</primer>

The user's first message: {request}

Which playbooks do you load before answering? Name them by their exact title as listed in the primer. Reply with \
JSON only: {{"load": ["<playbook title>", ...]}} (an empty list when none match)."""


def done(path):
    try:
        return {json.loads(line)["qid"] for line in open(path)}
    except FileNotFoundError:
        return set()


def route(primer, request):
    for _ in range(3):
        try:
            r = common.llm_client("r9-router").chat.completions.create(
                model=common.MODEL, messages=[{"role": "user", "content": ROUTER.format(primer=primer, request=request)}])
            d = json.loads(re.search(r"\{.*\}", r.choices[0].message.content or "", re.S).group(0))
            return [str(s) for s in d.get("load", [])]
        except Exception:  # noqa: BLE001 - retry, then load nothing (recorded)
            time.sleep(3)
    return None


def main():
    srv, system = sys.argv[1], sys.argv[2]
    out = common.DATA / "ctx" / f"{system}.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    skip = done(out)
    m = MCP([srv])
    try:
        ptxt0, _ = m.call("primer", {})
        ptxt0 = json.loads(ptxt0)["hookSpecificOutput"]["additionalContext"]
        cslug = re.search(r'character_playbook_get\(slug="([^"]+)"', ptxt0).group(1)
        lst = json.loads(m.call("brutha_tool_call", {"tool": "character_playbook_list",
                                                     "arguments": {"slug": cslug, "workspace": "personal"}})[0])
        by_title = {p["title"].strip().lower(): p["playbook_slug"] for p in lst["playbooks"]}
        by_title.update({p["playbook_slug"]: p["playbook_slug"] for p in lst["playbooks"]})
        for q in common.questions():
            if q["id"] in skip:
                continue
            t0 = time.time()
            text, raw = m.call("primer", {})
            t_primer = time.time() - t0
            try:
                primer = json.loads(text)["hookSpecificOutput"]["additionalContext"]
            except Exception:  # noqa: BLE001 - keep the raw reply
                primer = text
            slug = (re.search(r'character_playbook_get\(slug="([^"]+)"', primer) or [None, None])[1]
            t1 = time.time()
            wanted = route(primer, q["question"])
            t_route = time.time() - t1
            loaded, t2 = [], time.time()
            for pb in wanted or []:
                pslug = by_title.get(pb.strip().lower(), pb)
                ptxt, praw = m.call("character_playbook_get", {"slug": slug, "playbook_slug": pslug, "workspace": "personal"})
                try:
                    p = json.loads(ptxt)["playbook"]
                    loaded.append((pb, f"[character_playbook_get {pb}]\n{p['title']}\n{p['content']}"))
                except Exception:  # noqa: BLE001 - a slug the agent invented: record it, load nothing
                    loaded.append((pb, None))
            t_get = time.time() - t2
            ctx = "\n\n".join([primer] + [c for _, c in loaded if c])
            rec = {"system": system, "qid": q["id"], "recall_secs": round(t_primer + t_route + t_get, 3),
                   "context_chars": len(ctx), "context": ctx, "native_answer": None,
                   "r9": {"primer_secs": round(t_primer, 3), "router_secs": round(t_route, 3), "get_secs": round(t_get, 3),
                          "primer_chars": len(primer), "router_failed": wanted is None,
                          "playbooks_requested": wanted, "playbooks_loaded": [s for s, c in loaded if c]}}
            with open(out, "a") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            print(f"captured {system} {q['id']} ctx={len(ctx)} primer={t_primer:.2f}s route={t_route:.1f}s "
                  f"loaded={rec['r9']['playbooks_loaded']}", flush=True)
    finally:
        m.close()


if __name__ == "__main__":
    main()
