"""lme_retry64k.py : while the g4 llama.cpp server runs at 8 x 64k (the round-6d reflect retry context), re-ask
LongMemEval reflect questions whose hypothesis was a context-overflow error. Same request as lme.py (reflect, with
"Current date" context). Writes lme/results/l4/hindsight-reflect_retry64k.jsonl; the original hyp file is untouched.
"""
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

R7 = Path(os.environ.get("R7", "."))
D = R7 / "lme/results/l4"
subset = {q["question_id"]: q for q in json.load(open(R7 / "lme/data/longmemeval_s_cleaned.json"))}  # same DATA as lme.py
hyp = [json.loads(l) for l in open(D / "hindsight-reflect_hyp.jsonl") if l.strip()]
out = D / "hindsight-reflect_retry64k.jsonl"
done = {json.loads(l)["question_id"] for l in open(out)} if out.exists() else set()
for h in hyp:
    qid = h["question_id"]
    if "exceeds the available context" not in h["hypothesis"] or qid in done:
        continue
    q = subset[qid]
    body = json.dumps({"query": q["question"], "context": f"Current date: {q['question_date']}"}).encode()
    req = urllib.request.Request(f"http://127.0.0.1:19304/v1/default/banks/lme-{qid}/reflect", body,
                                 {"content-type": "application/json"}, method="POST")
    t = time.time()
    try:
        r = json.load(urllib.request.urlopen(req, timeout=1800))
        rec = {"question_id": qid, "hypothesis": r.get("text", "")}
    except urllib.error.HTTPError as e:
        rec = {"question_id": qid, "hypothesis": f"[reflect error] HTTP {e.code}: {e.read().decode('utf-8', 'replace')[:300]}"}
    rec.update(recall_secs=round(time.time() - t, 2), context_chars=0, retried_ctx64k=True)
    with open(out, "a") as f:
        f.write(json.dumps(rec) + "\n")
    print(qid, rec["recall_secs"], rec["hypothesis"][:120])
