"""Round 6d LongMemEval-S driver (official data, official reader/judge prompts; judge model = Haiku, see report).

  subset  N            -> lme/subset.json  (stratified by question_type incl. _abs, seed 7, fixed before any run)
  ingest  QID...|all   -> Hindsight-local bank lme-<qid> on the AWS instance (tunnel 127.0.0.1:19303)
  wait    QID...|all   -> block until retain + consolidation finished for those banks; record timings
  ask     hindsight|vault  -> answers (hypothesis jsonl in the official format) via Haiku reader
  judge   hindsight|vault|hindsight-reflect -> official get_anscheck_prompt, Haiku judge, temperature 0

Hindsight arm: every session is retained as one item (timestamp = haystack date, document_id = session id),
oldest first, through the same /memories endpoint the Hermes plugin uses. Recall: /memories/recall with
query_timestamp = question date, defaults otherwise (budget mid, max_tokens 4096). Reflect = Hindsight's own answer.
Vault arm: same sessions as Markdown notes in the vault-memory BM25 index (round-3 settings: TOP_K/PER_FILE).
"""
import json
import os
import random
import re
import sys
import time
import urllib.error
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

R7 = Path(os.environ.get("R7", "."))
L = R7 / "lme"
DATA = L / "data/longmemeval_s_cleaned.json"
SUB = L / "subset.json"
API = os.environ.get("LME_API", "http://127.0.0.1:19303")
OUT = L / "results" / os.environ.get("LME_ARM", "l3"); OUT.mkdir(parents=True, exist_ok=True)  # l3 = Gemma 3 12B, l4 = Gemma 4 E2B, vault
sys.path.insert(0, str(L / "src/LongMemEval/src/evaluation"))

READ_FACTS = ('I will give you several facts extracted from history chats between you and a user. Please answer the question '
              'based on the relevant facts. Answer the question step by step: first extract all the relevant information, and '
              'then reason over the information to get the answer.\n\n\nHistory Chats:\n\n{}\n\nCurrent Date: {}\nQuestion: {}\nAnswer (step by step):')
READ_CHATS = ('I will give you several history chats between you and a user. Please answer the question based on the relevant chat '
              'history. Answer the question step by step: first extract all the relevant information, and then reason over the '
              'information to get the answer.\n\n\nHistory Chats:\n\n{}\n\nCurrent Date: {}\nQuestion: {}\nAnswer (step by step):')


def load():
    return {q["question_id"]: q for q in json.load(open(DATA))}


def subset_ids():
    ids = json.load(open(SUB))["ids"]
    only = os.environ.get("LME_ONLY")  # comma list: restrict ask/judge to these (e.g. the ones actually ingested)
    return [i for i in ids if i in only.split(",")] if only else ids


def http(method, path, body=None, timeout=1800):
    req = urllib.request.Request(API + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def ts(d):  # '2023/05/20 (Sat) 02:21' -> ISO
    return datetime.strptime(re.sub(r" \(\w+\)", "", d), "%Y/%m/%d %H:%M").isoformat()


def session_text(sess):
    return "\n".join(f"{t['role']}: {t['content']}" for t in sess)


def bank(qid):
    return "lme-" + re.sub(r"[^A-Za-z0-9_-]", "-", qid)


def live_ops(b):
    n = 0
    for st in ("pending", "processing"):
        n += http("GET", f"/v1/default/banks/{b}/operations?status={st}&limit=1")["total"]
    return n


def cmd_subset(n):
    d = json.load(open(DATA))
    strata = defaultdict(list)
    for q in d:
        strata[q["question_type"] + ("_abs" if "_abs" in q["question_id"] else "")].append(q["question_id"])
    rnd = random.Random(7)
    ids = []
    for k in sorted(strata):
        v = sorted(strata[k]); rnd.shuffle(v)
        ids += v[:max(1, round(n * len(v) / len(d)))]
    json.dump({"seed": 7, "n": len(ids), "source": "xiaowu0162/longmemeval-cleaned@98d7416c longmemeval_s_cleaned.json "
               "sha256 d6f21ea9d60a0d56f34a05b609c79c88a451d2ae03597821ea3d5a9678c3a442",
               "by_type": Counter(k for k in strata for i in ids if i in strata[k]), "ids": ids}, open(SUB, "w"), indent=1)
    print(len(ids), Counter(k for k in strata for i in ids if i in strata[k]))


def targets(args):
    return subset_ids() if args == ["all"] else args


def cmd_ingest(args):
    d = load()
    for qid in targets(args):
        mark = OUT / f"ingest_{bank(qid)}.json"
        if mark.exists():
            continue
        q = d[qid]; b = bank(qid); t0 = time.time()
        order = sorted(range(len(q["haystack_sessions"])), key=lambda i: ts(q["haystack_dates"][i]))
        items = [{"content": session_text(q["haystack_sessions"][i]), "timestamp": ts(q["haystack_dates"][i]),
                  "document_id": q["haystack_session_ids"][i], "context": "chat session between the user and an AI assistant"}
                 for i in order]
        chars = sum(len(i["content"]) for i in items)
        for i in range(0, len(items), 8):  # 8 sessions per async retain call, oldest first
            http("POST", f"/v1/default/banks/{b}/memories", {"items": items[i:i + 8], "async": True})
        json.dump({"qid": qid, "bank": b, "sessions": len(items), "chars": chars, "t_submit": t0,
                   "submit_secs": round(time.time() - t0, 1)}, open(mark, "w"))
        print(qid, b, len(items), "sessions", chars, "chars submitted", flush=True)


def cmd_wait(args):
    for qid in targets(args):
        b = bank(qid); mark = OUT / f"ingest_{bank(qid)}.json"; m = json.load(open(mark))
        if "t_done" in m:
            continue
        while True:
            s = http("GET", f"/v1/default/banks/{b}/stats")
            n = live_ops(b) + s.get("pending_consolidation", 0)
            if n == 0:
                break
            time.sleep(30)
        m.update(t_done=time.time(), wall_secs=round(time.time() - m["t_submit"], 1),
                 stats={k: s.get(k) for k in ("total_nodes", "total_documents", "total_observations", "failed_operations",
                                              "failed_consolidation", "nodes_by_fact_type")})
        json.dump(m, open(mark, "w"))
        print(qid, "done", m["wall_secs"], "s", m["stats"], flush=True)


def haiku(tag, prompt, max_tokens=None):
    import openai
    c = openai.OpenAI(base_url=f"http://127.0.0.1:{os.environ.get('PROXY_PORT', '8891')}/r7-{tag}/v1", api_key="local-subscription-proxy", timeout=600)
    kw = {"max_tokens": max_tokens} if max_tokens else {}
    for a in range(6):
        try:
            r = c.chat.completions.create(model="claude-haiku-4-5", temperature=0,
                                          messages=[{"role": "user", "content": prompt}], **kw)
            return (r.choices[0].message.content or "").strip()
        except Exception as e:
            print("retry", a, str(e)[:200], flush=True); time.sleep(20 * (a + 1))
    raise RuntimeError("haiku failed")


def hs_context(qid, q):
    b = bank(qid); t = time.time()
    r = http("POST", f"/v1/default/banks/{b}/memories/recall", {"query": q["question"], "query_timestamp": ts(q["question_date"])})
    secs = time.time() - t
    lines = []
    for x in r.get("results", []):
        when = x.get("occurred_start") or x.get("mentioned_at") or ""
        lines.append(f"- [{when[:10]}] {x['text']}")
    return "\n".join(lines), secs


def vault_context(qid, q):
    sys.path.insert(0, str(R7 / "repo"))
    from bakeoff.run_baselines import PER_FILE, TOP_K
    from vault_memory.index import STOP, VaultIndex
    root = L / "vault" / bank(qid); idx_p = L / "vault" / f"{bank(qid)}.sqlite"
    if not idx_p.exists():
        for i, s in enumerate(q["haystack_sessions"]):
            d = ts(q["haystack_dates"][i])
            p = root / "memory/chat" / f"{d[:10]}-{i:03d}-{q['haystack_session_ids'][i]}.md"
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(f'---\ntitle: "chat {q["haystack_session_ids"][i]}"\ndate: {d}\nkind: chat\n---\n\n'
                         f"# chat session {q['haystack_dates'][i]}\n\n{session_text(s)}\n", encoding="utf-8")
        VaultIndex(root, idx_p).update()
    t = time.time()
    hits = VaultIndex(root, idx_p, stop=STOP).search(q["question"], k=TOP_K, chars=PER_FILE)
    ctx = "\n\n".join(f"### [{i}] {h['title']} | date: {h['date']}\n\n{h['excerpt']}" for i, h in enumerate(hits, 1))
    return ctx, time.time() - t


def cmd_ask(system):
    d = load(); p = OUT / f"{system}_hyp.jsonl"
    done = {json.loads(l)["question_id"] for l in open(p)} if p.exists() else set()
    for qid in subset_ids():
        if qid in done:
            continue
        q = d[qid]
        if system == "hindsight-reflect":
            # full-consolidation rerun: a reflect that fails server-side (e.g. Hindsight's OutputTooLongError on the
            # local model) is retried once; if it fails again the error text is the hypothesis (judged as given).
            # LME_PRIOR_FAIL="<qid>|<error>": that qid's first attempt already failed in an earlier (crashed) run.
            prior = os.environ.get("LME_PRIOR_FAIL", "").split("|", 1)
            t = time.time(); errs = [prior[1]] if prior[0] == qid else []
            for attempt in range(2 - len(errs)):
                try:
                    r = http("POST", f"/v1/default/banks/{bank(qid)}/reflect", {"query": q["question"],
                             "context": f"Current date: {q['question_date']}"})
                    break
                except urllib.error.HTTPError as e:
                    errs.append(f"HTTP {e.code}: {e.read().decode('utf-8', 'replace')[:300]}")
                    r = None
            rec = {"question_id": qid, "hypothesis": r.get("text", "") if r else f"[reflect error] {errs[-1]}",
                   "recall_secs": round(time.time() - t, 2), "context_chars": 0}
            if errs:
                rec["reflect_errors"] = errs
        else:
            ctx, secs = hs_context(qid, q) if system == "hindsight" else vault_context(qid, q)
            tmpl = READ_FACTS if system == "hindsight" else READ_CHATS
            hyp = haiku(f"lme-{system}-reader", tmpl.format(ctx[:60000], q["question_date"], q["question"]))
            rec = {"question_id": qid, "hypothesis": hyp, "recall_secs": round(secs, 2), "context_chars": len(ctx)}
        with open(p, "a") as f:
            f.write(json.dumps(rec) + "\n")
        print(qid, rec["recall_secs"], rec["context_chars"], rec["hypothesis"][-120:].replace("\n", " "), flush=True)


def cmd_judge(system):
    # Official prompt text: get_anscheck_prompt's source is taken verbatim from the upstream evaluate_qa.py via ast
    # (the module's top-level imports need numpy/tqdm/backoff, which this venv doesn't have).
    import ast
    src = (L / "src/LongMemEval/src/evaluation/evaluate_qa.py").read_text()
    fn = next(n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name == "get_anscheck_prompt")
    ns = {}; exec(compile(ast.Module([fn], []), "evaluate_qa.py", "exec"), ns)
    get_anscheck_prompt = ns["get_anscheck_prompt"]
    d = load(); hyp = [json.loads(l) for l in open(OUT / f"{system}_hyp.jsonl")]
    p = OUT / f"{system}_eval.jsonl"
    done = {json.loads(l)["question_id"] for l in open(p)} if p.exists() else set()
    for h in hyp:
        if h["question_id"] in done:
            continue
        q = d[h["question_id"]]
        pr = get_anscheck_prompt(q["question_type"], q["question"], q["answer"], h["hypothesis"],
                                 abstention="_abs" in h["question_id"])
        resp = haiku(f"lme-{system}-judge", pr, max_tokens=10)
        h["autoeval_label"] = {"model": "claude-haiku-4-5", "label": "yes" in resp.lower(), "raw": resp}
        with open(p, "a") as f:
            f.write(json.dumps(h) + "\n")
    ev = [json.loads(l) for l in open(p)]
    by = defaultdict(list)
    for e in ev:
        by[d[e["question_id"]]["question_type"]].append(e["autoeval_label"]["label"])
    acc = sum(e["autoeval_label"]["label"] for e in ev) / len(ev)
    summ = {"system": system, "n": len(ev), "accuracy": round(acc, 4),
            "by_type": {k: [round(sum(v) / len(v), 4), len(v)] for k, v in sorted(by.items())},
            "abstention": [sum(e["autoeval_label"]["label"] for e in ev if "_abs" in e["question_id"]),
                           sum(1 for e in ev if "_abs" in e["question_id"])]}
    json.dump(summ, open(OUT / f"{system}_score.json", "w"), indent=1)
    print(json.dumps(summ))


if __name__ == "__main__":
    c, a = sys.argv[1], sys.argv[2:]
    {"subset": lambda: cmd_subset(int(a[0])), "ingest": lambda: cmd_ingest(a), "wait": lambda: cmd_wait(a),
     "ask": lambda: cmd_ask(a[0]), "judge": lambda: cmd_judge(a[0])}[c]()
