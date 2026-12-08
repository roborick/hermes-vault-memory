"""One LongMemEval question through Hermes' session_search (run by lme_run.py in a throwaway HERMES_HOME).

Writes the question's haystack sessions with Hermes' persistence API (session id = LME session id, timestamps = the
haystack date), then calls tools.session_search_tool.session_search(query=<keywords>, limit=10, detail="full").
Prints one JSON line: {"ranked": [session ids in returned order], "context": <tool JSON>}.
"""
import json
import os
import sys
import time
from datetime import datetime

HOME = os.environ["HERMES_HOME"]
assert os.path.realpath(HOME) != os.path.realpath(os.path.expanduser("~/.hermes")), "never the live profile"
sys.path.insert(0, os.environ.get("HERMES_AGENT_SRC", "hermes-agent"))
sys.path.insert(0, os.environ.get("REPO", "."))

from persistence.conversation.messages import NewMessage  # noqa: E402
from persistence.conversation.sessions import NewSession  # noqa: E402
from persistence_assembly import open_persistence, profile_scope  # noqa: E402


def ts(d):
    # LME dates look like "2023/05/20 (Sat) 02:21"
    try:
        return datetime.strptime(d.split(" (")[0] + " " + d.split(") ")[-1], "%Y/%m/%d %H:%M").timestamp()
    except Exception:  # noqa: BLE001
        return time.time()


def main():
    e = json.load(open(sys.argv[1]))
    p = open_persistence(profile_scope(home=HOME), eager=True)
    # neutral ids: LME's own ids contain "answer_", which would leak the gold session to the reader
    ids = e["haystack_session_ids"]
    for i, (d, s) in enumerate(zip(e["haystack_dates"], e["haystack_sessions"])):
        sid = f"s{i:03d}"
        p.sessions.create(NewSession(session_id=sid, source="cli", model="lme"))
        first = next((t["content"] for t in s if t["role"] == "user"), "")[:80]
        t = first.replace("\n", " ") or sid
        try:
            p.sessions.set_title(sid, t)
        except Exception:  # noqa: BLE001 - LME repeats opening turns across sessions; Hermes titles are unique
            p.sessions.set_title(sid, f"{t[:70]} ({sid})")
        t0 = ts(d)
        for j, t in enumerate(s):
            p.messages.append(sid, NewMessage.from_live({"role": t["role"], "content": t["content"],
                                                         "timestamp": t0 + j}))
        p.sessions.end(sid, "user_exit")
    p.close()
    if "--write-only" in sys.argv:
        print(json.dumps({"ids": ids}))
        return
    from tools.session_search_tool import session_search
    from vault_memory.index import STOP, keywords
    raw = session_search(query=" ".join(keywords(e["question"], STOP)), limit=10, detail="full")
    try:
        ranked = [ids[int(r["session_id"][1:])] for r in json.loads(raw).get("results", []) if r.get("session_id")]
    except ValueError:
        ranked = []
    print(json.dumps({"ranked": [r for r in ranked if r], "context": raw}))


if __name__ == "__main__":
    main()
