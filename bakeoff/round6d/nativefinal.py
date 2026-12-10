"""nativefinal.py <R7> <tag> <ctx-label>: build results/hindsight-aws-<tag>-nativefinal_answers.jsonl the same way
round 6d did. Native answers are copied unchanged. For each qid listed in -retry-qids.txt (first answer was a
llama.cpp context overflow), the answer becomes the retried reflect result: the "result" field when the tool returned
JSON with one, otherwise the raw text (e.g. an error). recall_secs is the retry's wall time.
"""
import json
import os
import sys
from pathlib import Path

R, T, CTXK = Path(sys.argv[1]) / "results", sys.argv[2], sys.argv[3]
S = f"hindsight-aws-{T}"
native = [json.loads(l) for l in open(R / f"{S}-native_answers.jsonl") if l.strip()]
rq = {x.strip() for x in open(R / f"{S}-retry-qids.txt") if x.strip()}
rp = R / f"{S}-native-retry.jsonl"
retry = {json.loads(l)["qid"]: json.loads(l) for l in open(rp) if l.strip()} if rp.exists() else {}
missing = rq - set(retry)
assert not missing, f"retry missing for {sorted(missing)}"
out = []
for a in native:
    b = dict(a, system=f"{S}-nativefinal")
    if a["qid"] in rq:
        r = retry[a["qid"]]
        txt = r["raw"].get("result", "")
        try:
            j = json.loads(txt)
            ans = j["result"] if isinstance(j, dict) and "result" in j else txt
        except (ValueError, TypeError):
            ans = txt
        b.update(answer=ans, recall_secs=r["secs"], **{f"retried_ctx{CTXK}": True})
    out.append(b)
assert len(out) == 42, len(out)
(R / f"{S}-nativefinal_answers.jsonl").write_text("".join(json.dumps(x) + "\n" for x in out))
print(T, "native", len(native), "retried", sorted(rq))
