"""Round 7 second judge (GPT family over the ChatGPT plan, Hermes' own openai-codex login), same frozen prompts as the
Haiku judge (round7/prompts.py). The client and credential handling are round 6's scripts/gpt_judge.py, imported.

  python gpt_judge.py <answers.jsonl> <out.jsonl> [model] [workers]       (needs R7_SCENARIOS for the private key)
out rows: {"arm", "qid", "label", "states_rule", "why", "model"}.
"""
import json
import os
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import importlib.util  # noqa: E402

_here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
# round 6 client (resolve_codex_runtime_credentials, codex headers), loaded by path: it puts the round 6 repo on
# sys.path for its own judge prompt, so the round 7 repo is put back in front afterwards
_spec = importlib.util.spec_from_file_location(
    "r6_gpt_judge", os.path.join(os.environ["R6_SCRIPTS"],
                                 "gpt_judge.py"))
g6 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(g6)
for _m in [m for m in sys.modules if m == "bakeoff" or m.startswith("bakeoff.")]:
    del sys.modules[_m]
sys.path.insert(0, _here)
from bakeoff.round7.prompts import JUDGE_SYSTEM, JUDGE_USER, SCORES  # noqa: E402

_lock = threading.Lock()


def call(model, msg):
    text = ""
    with g6.client().responses.stream(model=model, instructions=JUDGE_SYSTEM, store=False,
                                      input=[{"role": "user", "content": [{"type": "input_text", "text": msg}]}]) as s:
        for ev in s:
            if ev.type == "response.output_text.delta":
                text += ev.delta
        s.get_final_response()
    return text


def grade(row, S, model):
    s = S[row["qid"]]
    msg = JUDGE_USER[s["category"]].format(situation=s["situation"], correct=s["correct"], wrong=s["wrong"],
                                           answer=row["answer"][:4000])
    err = ""
    for attempt in range(5):
        try:
            d = json.loads(re.search(r"\{.*\}", call(model, msg), re.S).group(0))
            if d.get("label") in SCORES[s["category"]]:
                return {"arm": row["arm"], "qid": row["qid"], "label": d["label"],
                        "states_rule": d.get("states_rule"), "why": d.get("why", ""), "model": model}
            err = f"bad label {d.get('label')}"
        except Exception as e:  # noqa: BLE001 - retried, then recorded as ERROR with the reason
            err = f"{type(e).__name__}: {str(e)[:200]}"
            if "401" in err:
                with g6._lock:
                    g6._client["c"] = None
            time.sleep(min(60, 5 * 2 ** attempt))
    return {"arm": row["arm"], "qid": row["qid"], "label": "ERROR", "why": err, "model": model}


def main():
    src, dst = sys.argv[1], sys.argv[2]
    model = sys.argv[3] if len(sys.argv) > 3 else "gpt-6.1-sol"
    workers = int(sys.argv[4]) if len(sys.argv) > 4 else 4
    S = {s["id"]: s for s in json.load(open(os.environ["R7_SCENARIOS"]))["scenarios"]}
    rows = [json.loads(x) for x in open(src)]
    done = set()
    if os.path.exists(dst):
        done = {(r["arm"], r["qid"]) for r in map(json.loads, open(dst)) if r["label"] != "ERROR"}
    todo = [r for r in rows if (r["arm"], r["qid"]) not in done and r["category"] in JUDGE_USER]
    print(f"{len(rows)} rows, {len(done)} done, {len(todo)} to grade with {model}", flush=True)
    n = 0
    with open(dst, "a") as f, ThreadPoolExecutor(workers) as ex:
        for r in ex.map(lambda x: grade(x, S, model), todo):
            with _lock:
                f.write(json.dumps(r) + "\n")
                f.flush()
            n += 1
            if n % 50 == 0:
                print(f"{n}/{len(todo)}", flush=True)
    print("done", n, flush=True)


if __name__ == "__main__":
    main()
