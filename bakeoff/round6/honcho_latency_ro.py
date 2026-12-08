"""Item 9: READ-ONLY timing of the live Honcho first-turn recall path (default profile, 127.0.0.1:8020).

Replays the four sequential reads the Honcho plugin's get_prefetch_context() makes on turn 1
(session summary, user-peer context with search_query, AI-peer context, message search) with the same
honcho-ai SDK the live gateway uses. No session/peer is created (Peer objects are lazy without metadata),
no messages are written, no config is read beyond honcho.json's base URL/workspace/key (never printed).
Session init for a brand-new chat (get-or-create session + peers) is a write, so it is NOT measured;
the totals are therefore a lower bound on the real first-turn wait.

  python -I honcho_latency_ro.py <out.json>
"""
import json
import statistics
import sys
import time
from pathlib import Path

from honcho import Honcho

cfg = json.load(open(Path.home() / ".hermes/honcho.json"))
host = cfg.get("hosts", {}).get("hermes", {})
BUDGET = float(host.get("firstTurnBaseWait", 3.0))
CTX_TOKENS = int(host.get("contextTokens", 2000))
key = cfg.get("apiKey") or cfg.get("api_key") or "local"
h = Honcho(base_url=cfg["baseUrl"], workspace_id=cfg["workspace"], api_key=key, timeout=60)
USER, AI = cfg.get("peerName", "user"), host.get("aiPeer", "hermes")

# Ordinary first messages (generic, no client data); the latency, not the content, is measured.
QUERIES = ["what did we decide about the CMS release", "is the garage light order sent",
           "check disk space", "what's the status of the memory bake-off", "remind me about the alert routing",
           "what's left on the website", "summarize yesterday's work", "did the receipts email go out",
           "which model should routine work use", "anything urgent this morning"]


def timed(fn):
    t = time.perf_counter()
    err = None
    try:
        fn()
    except Exception as e:  # noqa: BLE001 - recorded per step, run continues
        err = f"{type(e).__name__}: {str(e)[:120]}"
    return time.perf_counter() - t, err


def main(out):
    # One existing recent session id for the summary read (listing is read-only).
    sessions = list(h.peer(USER).sessions())[:1] if hasattr(h.peer(USER), "sessions") else []
    sid = sessions[0].id if sessions else None
    runs = []
    for rnd in range(2):
        for q in QUERIES:
            steps = {}
            if sid:
                steps["summary"] = timed(lambda: h.session(sid).context(summary=True, tokens=CTX_TOKENS))
            steps["user_peer_context"] = timed(lambda: h.peer(AI).context(target=USER, search_query=q))
            steps["ai_peer_context"] = timed(lambda: h.peer(AI).context(target=AI))
            steps["message_search"] = timed(lambda: h.search(q, filters={"peer_perspective": USER}, limit=10))
            total = sum(s[0] for s in steps.values())
            runs.append({"round": rnd, "query_n": QUERIES.index(q), "total_s": round(total, 3),
                         "steps": {k: {"s": round(v[0], 3), "err": v[1]} for k, v in steps.items()}})
            print(f"r{rnd} q{QUERIES.index(q)} total {total:.2f}s " +
                  " ".join(f"{k}={v[0]:.2f}{'!' if v[1] else ''}" for k, v in steps.items()), flush=True)
    tot = [r["total_s"] for r in runs]
    res = {"budget_firstTurnBaseWait_s": BUDGET, "n": len(tot), "p50_s": round(statistics.median(tot), 2),
           "p90_s": round(sorted(tot)[int(0.9 * len(tot)) - 1], 2), "max_s": max(tot), "min_s": min(tot),
           "over_budget": sum(t > BUDGET for t in tot),
           "step_p50_s": {k: round(statistics.median(r["steps"][k]["s"] for r in runs if k in r["steps"]), 2)
                          for k in runs[0]["steps"]},
           "errors": sum(1 for r in runs for s in r["steps"].values() if s["err"]),
           "note": "lower bound: new-chat session init (writes) not measured", "runs": runs}
    json.dump(res, open(out, "w"), indent=1)
    print(json.dumps({k: v for k, v in res.items() if k != "runs"}, indent=1))


if __name__ == "__main__":
    main(sys.argv[1])
