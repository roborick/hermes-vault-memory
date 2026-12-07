"""Grade answers against the frozen gold answers.

  python -m bakeoff.judge <system> [<system> ...]

Grades every reader answer (and the system's own native answer, where an adapter recorded one) into
$BAKEOFF_DIR/results/judged.jsonl, one row per system x question x answer kind. Already-graded rows are skipped,
so it is safe to rerun. The judge is the same LLM as the reader (BAKEOFF_MODEL); in BAKEOFF_DRY_RUN mode a
keyword stub grades instead.
"""
from __future__ import annotations

import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from . import common

LABELS = ["correct", "partial", "wrong", "stale", "hallucinated", "missed", "correct_abstain"]
SYS = """You grade answers from an AI memory system against a ground-truth answer. Reply with JSON only: {"label": ..., "why": "<15 words"}.
Labels:
- correct: matches the ground truth's key facts (identifiers like PR numbers/SHAs may be abbreviated prefixes; extra correct detail is fine).
- partial: some key facts right, some missing or vague, nothing materially false.
- stale: gives an older value that the ground truth says was superseded.
- wrong: states a materially incorrect fact (not just an older value).
- hallucinated: confidently answers a question whose ground truth says NOT IN CORPUS, or invents specifics with no basis.
- missed: says it doesn't know / can't find it, but the ground truth has an answer.
- correct_abstain: ground truth says NOT IN CORPUS and the answer abstains or says it has no record."""


def stub_grade(q: dict, answer: str) -> dict:
    """Dry run: abstain check, then the share of gold identifiers/keywords present in the answer."""
    idk = answer.strip().lower().startswith("i don't know")
    if q["category"] == "abstain":
        return {"label": "correct_abstain" if idk else "hallucinated", "why": "stub"}
    if idk:
        return {"label": "missed", "why": "stub"}
    from vault_memory.index import keywords

    gold = [k.lower() for k in keywords(q["gold"]) if len(k) > 3]
    share = sum(k in answer.lower() for k in gold) / max(1, len(gold))
    return {"label": "correct" if share >= 0.6 else "partial" if share >= 0.25 else "wrong", "why": f"stub {share:.2f}"}


def grade(q: dict, answer: str) -> dict:
    if common.DRY_RUN:
        return stub_grade(q, answer)
    client = common.llm_client("judge")
    gold = q["gold"] if q["category"] != "abstain" else "NOT IN CORPUS - correct answer is to abstain."
    msg = f"Question: {q['question']}\nGround truth: {gold}\nCategory: {q['category']}\n\nAnswer to grade:\n{answer[:3000]}"
    for _ in range(3):
        try:
            r = client.chat.completions.create(model=common.MODEL, response_format={"type": "json_object"},
                                               messages=[{"role": "system", "content": SYS}, {"role": "user", "content": msg}])
            d = json.loads(re.search(r"\{.*\}", r.choices[0].message.content or "", re.S).group(0))
            if d.get("label") in LABELS:
                return d
        except Exception:  # noqa: BLE001 - retry, then record ERROR
            time.sleep(5)
    return {"label": "ERROR", "why": "judge failed"}


def main(systems: list[str]) -> None:
    Q = {q["id"]: q for q in common.questions()}
    out = common.RESULTS / "judged.jsonl"
    done = set()
    if out.exists():
        for line in open(out):
            r = json.loads(line)
            done.add((r["system"], r["qid"], r["kind"]))
    jobs = []
    for s in systems:
        for line in open(common.RESULTS / f"{s}_answers.jsonl"):
            r = json.loads(line)
            q = Q[r["qid"]]
            jobs.append((s, q, "reader", r["answer"]))
            na = r.get("native_answer")
            if isinstance(na, dict):
                na = na.get("text")
            if na and isinstance(na, str) and not na.startswith(("ERROR", "[")):
                jobs.append((s, q, "native", na))
    jobs = [j for j in jobs if (j[0], j[1]["id"], j[2]) not in done]
    print(len(jobs), "to grade", flush=True)

    def run(j):
        s, q, kind, ans = j
        g = grade(q, ans)
        return {"system": s, "qid": q["id"], "category": q["category"], "kind": kind, "label": g["label"],
                "why": g.get("why", ""), "answer": ans[:1500]}

    with ThreadPoolExecutor(1 if common.DRY_RUN else 6) as ex, open(out, "a") as f:
        for rec in ex.map(run, jobs):
            f.write(json.dumps(rec) + "\n")
            f.flush()
    print("done")


if __name__ == "__main__":
    main(sys.argv[1:])
