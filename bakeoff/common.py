"""Shared helpers for every system adapter in the bake-off.

Layout of a run directory (BAKEOFF_DIR, default ./bakeoff-run; keep it OUT of any public repo):
  corpus/episodes.jsonl        one JSON object per history item: {n, id, kind, source, ts, date, title, text}
  corpus/questions_frozen.json {"frozen_at", "corpus_episodes_sha256", "questions": [{id, category, question, gold}]}
  results/                     <system>_answers.jsonl, <system>_ingest.json, judged.jsonl, scorecard.json, usage.jsonl
  data/                        per-system stores

Every adapter:
  ingest: for ep in episodes(): write ep["text"] into the system (oldest first); log with IngestLog(system)
  ask:    for q in questions(): ctx = <the system's recall for q["question"]>;
          answer_with_reader(system, q, ctx, recall_secs)  -> results/<system>_answers.jsonl

LLM access: any OpenAI-compatible endpoint.
  BAKEOFF_LLM_BASE_URL  e.g. https://api.anthropic.com/v1/ (OpenAI-compatible), http://127.0.0.1:11434/v1, or a
                        local proxy. A literal "{tag}" in the URL is replaced by the call's tag ("<system>",
                        "<system>-reader", "judge") so a proxy can account usage per system.
  BAKEOFF_LLM_API_KEY   API key (default "local")
  BAKEOFF_MODEL         model name for the reader and the judge (default claude-haiku-4-5)
  BAKEOFF_USER_LABEL    speaker label used for the user in episodes (default "User")
  BAKEOFF_DRY_RUN=1     no LLM at all: an extractive stub reader and a keyword stub judge. For CI and for
                        checking the plumbing on the sample corpus. Its scores mean nothing.
"""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("BAKEOFF_DIR", "bakeoff-run")).expanduser().resolve()
CORPUS = ROOT / "corpus"
RESULTS = ROOT / "results"
DATA = ROOT / "data"
USER_LABEL = os.environ.get("BAKEOFF_USER_LABEL", "User")
MODEL = os.environ.get("BAKEOFF_MODEL", "claude-haiku-4-5")
DRY_RUN = os.environ.get("BAKEOFF_DRY_RUN", "") not in ("", "0", "false")
SAMPLE = HERE / "sample"

READER_SYSTEM = (
    f"You answer questions about the user's work history using ONLY the memory context provided. "
    f"The user's AI assistant is called Hermes; the user appears as '{USER_LABEL}'. If the context does not "
    "contain the answer, reply exactly: I don't know. If the context shows a value changed over time, give the "
    "most recent value. Be brief: one or two sentences, include exact identifiers (PR numbers, commit SHAs, IDs, "
    "version numbers) when the context has them. Never guess."
)
IDK = "I don't know."


def ensure_dirs() -> None:
    for d in (CORPUS, RESULTS, DATA):
        d.mkdir(parents=True, exist_ok=True)


def llm_base(tag: str) -> str:
    base = os.environ.get("BAKEOFF_LLM_BASE_URL", "http://127.0.0.1:8898/{tag}/v1")
    return base.replace("{tag}", tag)


def llm_key() -> str:
    return os.environ.get("BAKEOFF_LLM_API_KEY", "local")


def llm_client(tag: str):
    import openai  # optional dependency: pip install openai

    return openai.OpenAI(base_url=llm_base(tag), api_key=llm_key(), timeout=600)


def episodes():
    with open(CORPUS / "episodes.jsonl", encoding="utf-8") as f:
        for line in f:
            yield json.loads(line)


def questions() -> list[dict]:
    qs = json.load(open(CORPUS / "questions_frozen.json", encoding="utf-8"))["questions"]
    for q in qs:  # accept both field names
        q.setdefault("gold", q.get("truth", ""))
    return qs


class IngestLog:
    def __init__(self, system: str):
        ensure_dirs()
        self.system = system
        self.path = RESULTS / f"{system}_ingest.json"
        self.t0 = time.time()
        self.items: list[dict] = []

    def add(self, n, secs, ok=True, err=None):
        self.items.append({"n": n, "secs": round(secs, 3), "ok": ok, "err": (str(err)[:300] if err else None)})

    def save(self, **extra):
        d = {"system": self.system, "wall_secs": round(time.time() - self.t0, 1), "episodes": len(self.items),
             "ok": sum(1 for i in self.items if i["ok"]), "items": self.items}
        d.update(extra)
        json.dump(d, open(self.path, "w"), indent=1)


def _stub_reader(question: str, context: str) -> str:
    """Dry run: return the context line sharing the most keywords with the question."""
    from vault_memory.index import keywords

    kws = [k.lower() for k in keywords(question)]
    best, score = "", 0
    for line in context.splitlines():
        s = sum(k in line.lower() for k in kws)
        if s > score:
            best, score = line.strip(), s
    return best[:400] if score >= 2 else IDK


def reader(system: str, question: str, context) -> str:
    ctx = context if isinstance(context, str) else json.dumps(context, ensure_ascii=False, indent=1)
    ctx = ctx[:60000]
    if DRY_RUN:
        return _stub_reader(question, ctx)
    r = llm_client(f"{system}-reader").chat.completions.create(model=MODEL, messages=[
        {"role": "system", "content": READER_SYSTEM},
        {"role": "user", "content": f"Memory context:\n<<<\n{ctx}\n>>>\n\nQuestion: {question}"}])
    return (r.choices[0].message.content or "").strip()


def answer_with_reader(system: str, q: dict, context, recall_secs: float, native_answer=None) -> dict:
    ensure_dirs()
    t = time.time()
    ans = reader(system, q["question"], context)
    text = context if isinstance(context, str) else json.dumps(context, ensure_ascii=False)
    rec = {"system": system, "qid": q["id"], "question": q["question"], "recall_secs": round(recall_secs, 3),
           "reader_secs": round(time.time() - t, 2), "context_chars": len(text), "context": text[:8000],
           "answer": ans, "native_answer": native_answer}
    with open(RESULTS / f"{system}_answers.jsonl", "a") as f:
        f.write(json.dumps(rec) + "\n")
    return rec


def speaker_re():
    """Matches the '[YYYY-MM-DD HH:MM] Speaker:' turn headers that build_corpus writes."""
    return re.compile(r"^\[(\d{4}-\d{2}-\d{2} \d{2}:\d{2})\] (" + re.escape(USER_LABEL) +
                      r"|Hermes|Kanban dispatcher):[ \t]?", re.M)
