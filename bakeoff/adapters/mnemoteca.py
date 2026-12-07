"""Mnemoteca (RunWield/mnemoteca, MIT, Go CLI; release v0.3.4 darwin_arm64 binary, checksum-verified) adapter.

  MNEMOTECA_BIN=<path to binary> MNEMOTECA_HOME=<empty dir> python -m bakeoff.adapters.mnemoteca ingest|ask <system>

Not a Hermes plugin: it is a CLI an agent calls (its README's "Other agents" instructions tell the agent to run
``mnemoteca search -f plain [query]``). HOME, XDG dirs, MNEMOTECA_DB_PATH and MNEMOTECA_CONFIG all point inside
MNEMOTECA_HOME, so nothing touches the real ~/.config or ~/.local. Defaults otherwise (Jina v5 nano embeddings via
ONNX Runtime, vector-first BM25 fusion, no reranker).

Ingest: one markdown document per corpus session (episodes of one session merged), "# title" then one "## [date]
Speaker" section per turn, added with ``add --file`` so Mnemoteca chunks it by headings. Knowledge notes go in as
their own markdown file. Ask: ``search -f json <question>`` with default settings; the JSON result is the context.
"""
from __future__ import annotations

import collections
import json
import os
import re
import subprocess
import sys
import tempfile
import time

from .. import common

BIN = os.environ.get("MNEMOTECA_BIN", "mnemoteca")
HOME = os.environ.get("MNEMOTECA_HOME", "")
if not HOME:
    sys.exit("set MNEMOTECA_HOME to an empty throwaway directory")
COLLECTION = "bakeoff"
TURN_RE = re.compile(r"^\[(\d{4}-\d\d-\d\d \d\d:\d\d)\] ([A-Za-z ]{1,20}):", re.M)


def env():
    e = {"PATH": "/usr/bin:/bin", "HOME": HOME, "XDG_DATA_HOME": f"{HOME}/data", "XDG_CONFIG_HOME": f"{HOME}/config",
         "XDG_CACHE_HOME": f"{HOME}/cache", "MNEMOTECA_DB_PATH": f"{HOME}/data/mnemoteca.db",
         "TMPDIR": f"{HOME}/tmp"}
    for d in ("data", "config/mnemoteca", "cache", "tmp"):
        os.makedirs(f"{HOME}/{d}", exist_ok=True)
    return e


def run(*args, inp=None):
    r = subprocess.run([BIN, *args], env=env(), capture_output=True, text=True, errors="replace", input=inp, cwd=HOME)
    if r.returncode:
        raise RuntimeError(f"mnemoteca {args[0]} failed: {r.stderr.strip()[:300]}")
    return r.stdout


def to_markdown(eps):
    out = [f"# {eps[0].get('title') or eps[0]['doc']}"]
    for ep in eps:
        text = ep["text"]
        ms = list(TURN_RE.finditer(text))
        if not ms:
            out.append(text.strip())
            continue
        for i, m in enumerate(ms):
            body = text[m.end(): ms[i + 1].start() if i + 1 < len(ms) else len(text)].strip()
            out.append(f"## [{m.group(1)}] {m.group(2)}\n\n{body}")
    return "\n\n".join(out) + "\n"


def du(path):
    return int(subprocess.check_output(["du", "-sk", str(path)]).split()[0]) * 1024 if os.path.exists(path) else 0


def ingest(system):
    t0 = time.time()
    print(run("setup")[-300:], flush=True)
    setup_secs = time.time() - t0
    try:
        run("init", "-n", COLLECTION)
    except RuntimeError as e:
        print("init:", e)
    log = common.IngestLog(system)
    groups = collections.OrderedDict()
    for ep in common.episodes():
        groups.setdefault(ep["doc"], []).append(ep)
    tmp = tempfile.mkdtemp(dir=f"{HOME}/tmp")
    for i, (doc, eps) in enumerate(groups.items()):
        t = time.time()
        path = os.path.join(tmp, f"s{i:04d}.md")
        with open(path, "w") as f:
            f.write(to_markdown(eps))
        err = None
        try:
            run("add", "-n", COLLECTION, "--file", path)
        except RuntimeError as e:
            err = str(e)
        os.unlink(path)
        for ep in eps:
            log.add(ep["n"], (time.time() - t) / len(eps), ok=err is None, err=err)
        if i % 25 == 0 or err:
            print(f"[{i}] {doc[:40]} {time.time() - t:.2f}s {err or ''}", flush=True)
    stats = run("stats", "--format", "json")
    log.save(partial=False, sessions=len(groups), setup_secs=round(setup_secs, 1), stats=json.loads(stats),
             store_bytes=du(f"{HOME}/data/mnemoteca.db"), model_bytes=du(f"{HOME}/data") - du(f"{HOME}/data/mnemoteca.db"),
             config={"version": run("version").strip(), "search": "defaults (-f json)"})


def ask(system):
    from ..parallel import ask_all

    def recall(question):
        out = run("search", "-n", COLLECTION, "-f", "json", question)
        try:
            n = json.loads(out).get("count")
        except ValueError:
            n = None
        return out, {"count": n}

    ask_all(system, recall)


if __name__ == "__main__":
    cmd, system = sys.argv[1:3]
    (ingest if cmd == "ingest" else ask)(system)
