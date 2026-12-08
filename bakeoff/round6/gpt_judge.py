"""Second judge (GPT family) over the ChatGPT subscription, using Hermes' own openai-codex login.

Credentials are resolved by Hermes' resolve_codex_runtime_credentials() (its locked auth store does any
refresh, exactly as any Hermes process would); the token is never printed or written. No Hermes session,
state.db or config is touched. Same SYS prompt and per-answer message as bakeoff/judge.py.

  python r6 gpt_judge.py <jobs.jsonl> <out.jsonl> [model] [workers]
jobs rows: {"key", "question", "gold", "category", "answer"}; out rows: {"key", "label", "why", "model"}.
"""
import os
import json
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.environ.get("HERMES_AGENT_SRC", "hermes-agent"))
sys.path.insert(0, os.environ.get("REPO", "."))
from bakeoff.judge import LABELS, SYS  # noqa: E402
from hermes_cli.auth_codex import resolve_codex_runtime_credentials  # noqa: E402
from agent.codex_headers import codex_cloudflare_headers  # noqa: E402
from openai import OpenAI  # noqa: E402

_lock = threading.Lock()
_client = {"c": None, "t": 0.0}


def client():
    with _lock:
        if _client["c"] is None or time.time() - _client["t"] > 600:
            cred = resolve_codex_runtime_credentials()
            _client["c"] = OpenAI(api_key=cred["api_key"], base_url=cred["base_url"],
                                  default_headers=codex_cloudflare_headers(cred["api_key"], base_url=cred["base_url"]),
                                  max_retries=0, timeout=120)
            _client["t"] = time.time()
        return _client["c"]


def call(model, msg):
    text = ""
    with client().responses.stream(model=model, instructions=SYS, store=False,
                                   input=[{"role": "user", "content": [{"type": "input_text", "text": msg}]}]) as s:
        for ev in s:
            if ev.type == "response.output_text.delta":
                text += ev.delta
        final = s.get_final_response()
    u = getattr(final, "usage", None)
    return text, (u.input_tokens if u else 0), (u.output_tokens if u else 0)


def call_plain(model, prompt):
    """One user message, no system instructions (LongMemEval's official judge prompt is a single user turn)."""
    text = ""
    with client().responses.stream(model=model, instructions="", store=False,
                                   input=[{"role": "user", "content": [{"type": "input_text", "text": prompt}]}]) as s:
        for ev in s:
            if ev.type == "response.output_text.delta":
                text += ev.delta
        s.get_final_response()
    return text, 0, 0


def grade(job, model):
    msg = (f"Question: {job['question']}\nGround truth: {job['gold']}\nCategory: {job['category']}\n\n"
           f"Answer to grade:\n{job['answer'][:3000]}")
    err = ""
    for attempt in range(5):
        try:
            text, ti, to = call(model, msg)
            d = json.loads(re.search(r"\{.*\}", text, re.S).group(0))
            if d.get("label") in LABELS:
                return {"key": job["key"], "label": d["label"], "why": d.get("why", ""), "model": model,
                        "in_tok": ti, "out_tok": to}
            err = f"bad label {d.get('label')}"
        except Exception as e:  # noqa: BLE001 - retried, then recorded as ERROR with the reason
            err = f"{type(e).__name__}: {str(e)[:200]}"
            if "401" in err:
                with _lock:
                    _client["c"] = None
            time.sleep(min(60, 5 * 2 ** attempt))
    return {"key": job["key"], "label": "ERROR", "why": err, "model": model}


def main():
    src, dst = sys.argv[1], sys.argv[2]
    model = sys.argv[3] if len(sys.argv) > 3 else "gpt-5.5"
    workers = int(sys.argv[4]) if len(sys.argv) > 4 else 4
    jobs = [json.loads(l) for l in open(src)]
    done = set()
    try:
        for l in open(dst):
            r = json.loads(l)
            if r["label"] != "ERROR":
                done.add(r["key"])
    except FileNotFoundError:
        pass
    todo = [j for j in jobs if j["key"] not in done]
    print(f"{len(jobs)} jobs, {len(done)} done, {len(todo)} to grade with {model}", flush=True)
    n = 0
    with open(dst, "a") as f, ThreadPoolExecutor(workers) as ex:
        for r in ex.map(lambda j: grade(j, model), todo):
            with _lock:
                f.write(json.dumps(r) + "\n")
                f.flush()
            n += 1
            if n % 50 == 0:
                print(f"{n}/{len(todo)}", flush=True)
    print("done", n, flush=True)


if __name__ == "__main__":
    main()
