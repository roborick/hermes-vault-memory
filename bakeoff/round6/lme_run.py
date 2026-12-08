"""Round 6 item 6: LongMemEval-S (cleaned, official) with the bake-off's cheap retrievers and the Haiku reader.

  python lme_run.py retrieve <vault|grep|session_search> [n_shard i_shard]
  python lme_run.py read <system> [workers]       # Haiku via the r6 proxy, official LME reader prompt (CoT variant)
  python lme_run.py judge <system> [workers]      # official evaluate_qa.py prompts; judge = gpt-6.1-sol (ChatGPT plan)
  python lme_run.py metrics                        # recall_any/all@k (k=1,5,10; non-abstention, official convention) + QA acc

Per question a fresh store is built from that question's own haystack (about 48 sessions):
  vault           one Markdown note per session (front matter date), the vault plugin's VaultIndex (FTS5 BM25, title x4)
  grep            one plain .md per session, the round-3 grep ranking (distinct keywords, then hits; ripgrep)
  session_search  sessions written through Hermes' own persistence API into a throwaway HERMES_HOME, then Hermes'
                  session_search tool (query = question keywords, limit 10, detail full); its JSON is the context
Context for the reader: sessions in the system's rank order until 33,000 chars (same budget as item 1), then shown in
date order in the official "### Session i / Session Date / Session Content" format (vault, grep). session_search's own
JSON output is cut at 33,000 chars instead (it is the tool's own format).
"""
import json
import os
import shutil
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

R6 = Path(os.environ.get("R6", "."))
LME = R6 / "lme"
DATA = json.load(open(LME / "data/longmemeval_s_cleaned.json"))
BUDGET = 33000
READER_T = ("I will give you several history chats between you and a user. Please answer the question based on the "
            "relevant chat history. Answer the question step by step: first extract all the relevant information, and "
            "then reason over the information to get the answer.\n\n\nHistory Chats:\n\n{}\n\nCurrent Date: {}\n"
            "Question: {}\nAnswer (step by step):")
_lock = threading.Lock()


def sess_text(turns):
    return "".join(f"\n\n{t['role']}: {t['content'].strip()}" for t in turns)


def history(entry, ranked_ids):
    by = {sid: (d, s) for sid, d, s in zip(entry["haystack_session_ids"], entry["haystack_dates"],
                                          entry["haystack_sessions"])}
    picked, used = [], 0
    for sid in ranked_ids:
        d, s = by[sid]
        block = sess_text(s)
        if used >= BUDGET:
            break
        picked.append((d, sid, block[: BUDGET - used]))
        used += len(block)
    picked.sort(key=lambda x: x[0])
    return "".join(f"\n### Session {i}:\nSession Date: {d}\nSession Content:\n{b}\n" for i, (d, _, b) in
                   enumerate(picked, 1))


def keywords_of(q):
    from vault_memory.index import STOP, keywords
    return keywords(q, STOP)


def rank_vault(entry, tmp):
    from vault_memory.index import VaultIndex
    root = tmp / "vault"
    for i, (sid, d, s) in enumerate(zip(entry["haystack_session_ids"], entry["haystack_dates"],
                                        entry["haystack_sessions"])):
        first = next((t["content"] for t in s if t["role"] == "user"), "")[:60].replace('"', "'").replace("\n", " ")
        p = root / f"s{i:03d}.md"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(f'---\ntitle: "{first}"\ndate: {d}\n---\n\n# {first}\n{sess_text(s)}\n')
    idx = VaultIndex(root, tmp / "vault.sqlite")
    idx.update()
    hits = idx.search(entry["question"], k=len(entry["haystack_session_ids"]), chars=200)
    ids = entry["haystack_session_ids"]
    return [ids[int(Path(h["path"]).stem[1:])] for h in hits]


def rank_grep(entry, tmp):
    from bakeoff import run_baselines as rb
    root = tmp / "plain"
    root.mkdir()
    for i, s in enumerate(entry["haystack_sessions"]):
        (root / f"s{i:03d}.md").write_text(sess_text(s).strip() + "\n")
    rb.PLAIN = root
    ts = keywords_of(entry["question"])
    distinct, hits = {}, {}
    for t in ts:
        for f, n in rb._count(t).items():
            distinct[f] = distinct.get(f, 0) + 1
            hits[f] = hits.get(f, 0) + n
    ranked = sorted(distinct, key=lambda f: (-distinct[f], -hits[f], f))
    ids = entry["haystack_session_ids"]
    return [ids[int(Path(f).stem[1:])] for f in ranked]


def ss_retrieve(entry, tmp):
    """Separate process per question (Hermes resolves HERMES_HOME at import)."""
    import subprocess
    home = tmp / "home"
    home.mkdir()
    inp = tmp / "entry.json"
    inp.write_text(json.dumps(entry))
    env = dict(os.environ, HERMES_HOME=str(home), HOME=str(tmp))
    r = subprocess.run([sys.executable, str(R6 / "scripts/lme_ss_one.py"), str(inp)], capture_output=True, text=True,
                       env=env, timeout=600)
    if r.returncode != 0:
        raise RuntimeError(r.stderr[-800:])
    return json.loads(r.stdout.strip().splitlines()[-1])


AV_BIN = os.environ.get("AGENTSVIEW_BIN", "agentsview")


def av_retrieve(entry, tmp):
    """agentsview v0.50.0: haystack written into a throwaway Hermes state.db (same path as session_search), synced into
    a throwaway agentsview archive (vectors off = its FTS arm), then `session search <question> --hybrid` (keyword
    fallback), the CLI twin of the MCP search_content call used in rounds 4-6. Ranked = distinct sessions in match order.
    Its private daemon is stopped after every question."""
    import subprocess
    home = tmp / "home"
    home.mkdir()
    inp = tmp / "entry.json"
    inp.write_text(json.dumps(entry))
    env = dict(os.environ, HERMES_HOME=str(home), HOME=str(tmp))
    r = subprocess.run([sys.executable, str(R6 / "scripts/lme_ss_one.py"), str(inp), "--write-only"], capture_output=True,
                       text=True, env=env, timeout=600)
    if r.returncode != 0:
        raise RuntimeError(r.stderr[-800:])
    ids = json.loads(r.stdout.strip().splitlines()[-1])["ids"]
    av = tmp / "av"
    av.mkdir()
    (av / "config.toml").write_text("[vector]\nenabled = false\n")
    aenv = {k: v for k, v in os.environ.items() if k != "AGENTSVIEW_NO_DAEMON"}
    aenv.update(HOME=str(tmp), AGENTSVIEW_DATA_DIR=str(av), HERMES_SESSIONS_DIR=str(home / "sessions"), DO_NOT_TRACK="1",
                AGENTSVIEW_TELEMETRY_ENABLED="0", TELEMETRY_ENABLED="0", AGENTSVIEW_DISABLE_UPDATE_CHECK="1",
                AGENTSVIEW_DESKTOP_AUTOUPDATE="0")
    try:
        subprocess.run([AV_BIN, "source", "sync"], env=dict(aenv, AGENTSVIEW_NO_DAEMON="1"), capture_output=True,
                       timeout=300, check=True)
        out = subprocess.run([AV_BIN, "session", "search", entry["question"], "--hybrid", "--include-automated",
                              "--include-one-shot", "--limit", "100", "--json"], env=aenv, capture_output=True,
                             text=True, timeout=300)
        data = json.loads(out.stdout or "{}")
    finally:
        subprocess.run([AV_BIN, "daemon", "stop"], env=aenv, capture_output=True, timeout=60)
    ranked = []
    for m in data.get("matches", []):
        sid = (m.get("session_id") or "").split(":")[-1]
        if sid.startswith("s") and sid[1:].isdigit():
            real = ids[int(sid[1:])]
            if real not in ranked:
                ranked.append(real)
    return ranked


def retrieve(system, nshard=1, ishard=0):
    out = LME / "ctx" / f"{system}.jsonl"
    out.parent.mkdir(exist_ok=True)
    done = {json.loads(l)["question_id"] for l in open(out)} if out.exists() else set()
    for k, entry in enumerate(DATA):
        if k % nshard != ishard or entry["question_id"] in done:
            continue
        t = time.time()
        tmp = Path(tempfile.mkdtemp(prefix=f"lme-{system}-", dir=str(LME / "tmp")))
        try:
            if system == "session_search":
                r = ss_retrieve(entry, tmp)
                ranked, ctx = r["ranked"], r["context"][:BUDGET]
            else:
                ranked = {"vault": rank_vault, "grep": rank_grep, "agentsview": av_retrieve}[system](entry, tmp)
                ctx = history(entry, ranked)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        rec = {"question_id": entry["question_id"], "ranked": ranked, "context": ctx, "secs": round(time.time() - t, 2)}
        with _lock, open(out, "a") as f:
            f.write(json.dumps(rec) + "\n")
        print(f"{system} {k} {entry['question_id']} ranked={len(ranked)} ctx={len(ctx)} {rec['secs']}s", flush=True)


def read(system, workers=4):
    from bakeoff import common
    ctx = {json.loads(l)["question_id"]: json.loads(l) for l in open(LME / "ctx" / f"{system}.jsonl")}
    out = LME / "results" / f"{system}_hyp.jsonl"
    out.parent.mkdir(exist_ok=True)
    done = {json.loads(l)["question_id"] for l in open(out)} if out.exists() else set()
    todo = [e for e in DATA if e["question_id"] in ctx and e["question_id"] not in done]
    print(system, "to read", len(todo), flush=True)

    def run(e):
        prompt = READER_T.format(ctx[e["question_id"]]["context"], e["question_date"], e["question"])
        for attempt in range(4):
            try:
                r = common.llm_client(f"lme-{system}-reader").chat.completions.create(
                    model=common.MODEL, messages=[{"role": "user", "content": prompt}], max_tokens=1500)
                hyp = (r.choices[0].message.content or "").strip()
                break
            except Exception as ex:  # noqa: BLE001
                hyp = f"ERROR: {ex}"
                time.sleep(10 * (attempt + 1))
        with _lock, open(out, "a") as f:
            f.write(json.dumps({"question_id": e["question_id"], "hypothesis": hyp}) + "\n")

    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(run, todo))


def judge(system, workers=4):
    sys.path.insert(0, str(LME / "src/LongMemEval/src/evaluation"))
    src = (LME / "src/LongMemEval/src/evaluation/evaluate_qa.py").read_text()
    ns = {}
    exec(src[src.index("def get_anscheck_prompt"): src.index("if __name__")], ns)  # official prompt builder only
    get_prompt = ns["get_anscheck_prompt"]
    sys.path.insert(0, str(R6 / "scripts"))
    import gpt_judge
    hyp = {json.loads(l)["question_id"]: json.loads(l)["hypothesis"] for l in open(LME / "results" / f"{system}_hyp.jsonl")}
    out = LME / "results" / f"{system}_eval.jsonl"
    done = {json.loads(l)["question_id"] for l in open(out) if '"ERROR' not in l} if out.exists() else set()
    todo = [e for e in DATA if e["question_id"] in hyp and e["question_id"] not in done]
    model = os.environ.get("LME_JUDGE", "gpt-6.1-sol")
    print(system, "to judge", len(todo), "with", model, flush=True)

    def run(e):
        p = get_prompt(e["question_type"], e["question"], e["answer"], hyp[e["question_id"]],
                       abstention="_abs" in e["question_id"])
        txt = "ERROR"
        for attempt in range(5):
            try:
                txt, _, _ = gpt_judge.call_plain(model, p)
                break
            except Exception as ex:  # noqa: BLE001
                txt = f"ERROR {ex}"
                time.sleep(5 * 2 ** attempt)
        rec = {"question_id": e["question_id"], "question_type": e["question_type"], "judge_raw": txt[:200],
               "autoeval_label": {"model": model, "label": "yes" in txt.lower()}}
        with _lock, open(out, "a") as f:
            f.write(json.dumps(rec) + "\n")

    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(run, todo))


def metrics():
    import collections
    sub = set(json.load(open(R6.parent / "bakeoff-r7/lme/subset.json"))["ids"]) if (R6.parent / "bakeoff-r7/lme/subset.json").exists() else set()
    ent = {e["question_id"]: e for e in DATA}
    res = {}
    for f in sorted((LME / "ctx").glob("*.jsonl")):
        system = f.stem
        ctx = [json.loads(l) for l in open(f)]
        rec = collections.defaultdict(list)
        for c in ctx:
            e = ent[c["question_id"]]
            if "_abs" in e["question_id"]:
                continue
            gold = set(e["answer_session_ids"])
            for k in (1, 5, 10):
                top = set(c["ranked"][:k])
                rec[f"recall_any@{k}"].append(bool(top & gold))
                rec[f"recall_all@{k}"].append(gold <= top)
        r = {"n_retrieved": len(ctx), **{k: round(100 * sum(v) / len(v), 1) for k, v in rec.items()}}
        ev = LME / "results" / f"{system}_eval.jsonl"
        if ev.exists():
            rows = {json.loads(l)["question_id"]: json.loads(l) for l in open(ev) if "ERROR" not in json.loads(l)["judge_raw"][:5]}
            lab = {q: x["autoeval_label"]["label"] for q, x in rows.items()}
            r["n_judged"] = len(lab)
            r["qa_accuracy"] = round(100 * sum(lab.values()) / max(1, len(lab)), 1)
            bt = collections.defaultdict(list)
            for q, v in lab.items():
                bt[ent[q]["question_type"] + ("_abs" if "_abs" in q else "")].append(v)
            r["qa_by_type"] = {t: [round(100 * sum(v) / len(v), 1), len(v)] for t, v in sorted(bt.items())}
            if sub:
                s = [lab[q] for q in sub if q in lab]
                r["qa_accuracy_r7_subset51"] = [round(100 * sum(s) / max(1, len(s)), 1), len(s)]
        res[system] = r
    json.dump(res, open(LME / "results" / "lme_metrics.json", "w"), indent=1)
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    (LME / "tmp").mkdir(exist_ok=True)
    cmd, *rest = sys.argv[1:]
    if cmd == "retrieve":
        retrieve(rest[0], int(rest[1]) if len(rest) > 1 else 1, int(rest[2]) if len(rest) > 2 else 0)
    elif cmd == "read":
        read(rest[0], int(rest[1]) if len(rest) > 1 else 4)
    elif cmd == "judge":
        judge(rest[0], int(rest[1]) if len(rest) > 1 else 4)
    else:
        metrics()
