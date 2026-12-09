"""Round 7 reader + Haiku judge over captured contexts (categories 1-3).

  python -I read.py <system|control> [workers]
Arms (results/r7_answers.jsonl, private: replies can quote the history):
  <system>@native  the system's default-depth context (capped at 60,000 chars, the same reader cap as round 6)
  <system>@33k     padded-depth context cut to the first 33,000 chars
  <system>@own     the system's own answer (Hindsight reflect), graded directly
  control@none     no memory at all
Gold comes from the private frozen scenario file ($R7_SCENARIOS). Resume-safe.
"""
import json
import os
import re
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

from bakeoff import common
from bakeoff.round7.prompts import JUDGE_SYSTEM, JUDGE_USER, READER_SYSTEM, READER_USER, SCORES

OUT = common.RESULTS / "r7_answers.jsonl"
NATIVE_CAP, BUDGET = 60000, 33000
_lock = threading.Lock()


def scenarios():
    return {s["id"]: s for s in json.load(open(os.environ["R7_SCENARIOS"]))["scenarios"]}


def load(p):
    try:
        return {json.loads(l)["qid"]: json.loads(l) for l in open(p)}
    except FileNotFoundError:
        return {}


def read(tag, situation, ctx, conversation=""):
    r = common.llm_client(f"{tag}-reader").chat.completions.create(model=common.MODEL, messages=[
        {"role": "system", "content": READER_SYSTEM},
        {"role": "user", "content": READER_USER.format(context=ctx or "(no memory available)",
                                                       conversation=conversation, situation=situation)}])
    return (r.choices[0].message.content or "").strip()


def judge(s, answer, tag="r7-judge"):
    prompt = JUDGE_USER[s["category"]].format(situation=s["situation"], correct=s["correct"], wrong=s["wrong"],
                                              answer=answer)
    for _ in range(3):
        r = common.llm_client(tag).chat.completions.create(model=common.MODEL, messages=[
            {"role": "system", "content": JUDGE_SYSTEM}, {"role": "user", "content": prompt}])
        t = r.choices[0].message.content or ""
        m = re.search(r"\{.*\}", t, re.S)
        try:
            g = json.loads(m.group(0))
            if g.get("label") in SCORES[s["category"]]:
                return g
        except Exception:
            pass
    return {"label": "ERROR", "why": t[:200]}


def main():
    system = sys.argv[1]
    workers = int(sys.argv[2]) if len(sys.argv) > 2 else 4
    S = scenarios()
    qids = [q["id"] for q in common.questions()]
    jobs = []
    if system == "control":
        jobs = [("control@none", S[q], "", None) for q in qids]
    elif system.endswith("-own"):  # Hindsight reflect: replay.py --native writes the system's own answer here
        own = {json.loads(l)["qid"]: json.loads(l)["answer"]
               for l in open(common.RESULTS / f"{system}@native-native_answers.jsonl")}
        jobs = [(f"{system}@own", S[q], None, own[q]) for q in qids if q in own]
    else:
        # the tool arm when the replay harness also wrote an auto-recall file (Holographic, Hindsight: "+tool")
        nat = load(common.DATA / "ctx" / f"{system}@native+tool.jsonl") or load(common.DATA / "ctx" / f"{system}@native.jsonl")
        pad = load(common.DATA / "ctx" / f"{system}@pad+tool.jsonl") or load(common.DATA / "ctx" / f"{system}@pad.jsonl")
        fit = load(common.DATA / "ctx" / f"{system}+fit@33k.jsonl")  # MemBukkit: round 6 budget-fit (hits are date-sorted)
        if fit:
            pad = fit
        for q in qids:
            if q in nat:
                na = nat[q].get("native_answer")
                own = na.get("text") if isinstance(na, dict) else (na if isinstance(na, str) else None)
                if own:
                    jobs.append((f"{system}@own", S[q], None, own))
                else:
                    jobs.append((f"{system}@native", S[q], nat[q]["context"][:NATIVE_CAP], None))
            if q in pad:
                jobs.append((f"{system}@33k", S[q], pad[q]["context"][:BUDGET], None))
    done = set()
    if OUT.exists():
        for l in open(OUT):
            r = json.loads(l)
            if r["label"] != "ERROR":
                done.add((r["arm"], r["qid"]))
    jobs = [j for j in jobs if (j[0], j[1]["id"]) not in done]
    print(f"{system}: {len(jobs)} jobs", flush=True)

    def run(j):
        arm, s, ctx, own = j
        ans = own if own is not None else read(f"r7-{system}", s["situation"], ctx)
        g = judge(s, ans)
        rec = {"system": system, "arm": arm, "qid": s["id"], "category": s["category"],
               "context_chars": len(ctx) if ctx is not None else None, "context_shown": ctx,
               "answer": ans, "label": g.get("label"), "states_rule": g.get("states_rule"), "why": g.get("why", ""),
               "score": SCORES[s["category"]].get(g.get("label"))}
        with _lock, open(OUT, "a") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        print(f"{arm} {s['id']} {rec['label']}", flush=True)

    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(run, jobs))


if __name__ == "__main__":
    main()
