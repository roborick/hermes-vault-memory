"""Arm C: Haiku distils the session history into an OKF v0.3 concept bundle (Karpathy LLM-wiki pattern).

  python distill.py extract      # 1 call per session note -> data/C/work/extract/<n>.json   (resume-safe)
  python distill.py canon        # entity-name canonicalisation per type, chunked             -> data/C/work/canon.json
  python distill.py synth        # 1 call per entity with >=2 facts (batched 4 small ones/call) -> data/C/work/synth/*.json
  python distill.py write        # deterministic: bundle files, indexes, log.md; also D (C + raw OKF sessions)

The distiller never sees the questions. Dates come from the session's own metadata, never from the model.
Published copy: three of the four example entity names in EXTRACT were replaced with generic ones (the run used names
from the user's own projects in the same slots), and the user's name is read from BAKEOFF_USER_LABEL.
Every fact keeps a link back to its source session (/sessions/YYYY/MM/<file>.md, the same paths as arm B), so links
resolve in D (hybrid) and are allowed-broken in C alone (SPEC 6.1: consumers MUST accept broken links).
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import sys
import threading
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from bakeoff import common
from okfcommon import DATA, area_tags, build_index, parse_vault_note, yq

A = DATA / "A" / "vault"
BB = DATA / "B" / "bundle"
W = DATA / "C" / "work"
TYPES = {"project": ("projects", "Project"), "decision": ("decisions", "Decision"), "person": ("people", "Person"),
         "pr": ("prs", "Pull Request"), "rule": ("rules", "Rule"), "system": ("systems", "System")}
_lock = threading.Lock()

EXTRACT = """You maintain a durable knowledge wiki of USER's work history with their AI assistant Hermes. Below is ONE session note \
(a chat, a Kanban worker run, or a saved knowledge note) from {date}.

Extract the durable facts worth remembering later: projects and their status; decisions USER made or approved; rules, \
policies and conventions; people (who they are, what they asked, approved or reported); pull requests, issues, commits, \
releases and tasks (numbers, SHAs, outcomes); systems and configuration (IDs, ports, versions, hosts, accounts). Skip \
chit-chat, tool noise and anything that is only true for a minute. Never include secrets, passwords or tokens.

Reply with JSON only:
{{"summary": "<one sentence: what this session was about and its outcome>",
 "facts": [{{"entity": "<short canonical name of the thing the fact is about, e.g. 'Acme CMS', 'acme-cms PR #1310', 'Dana', 'PagerDuty outage routing'>",
            "type": "project|decision|person|pr|rule|system",
            "fact": "<one self-contained sentence, exact identifiers verbatim, the value as of this session>",
            "change": "<if this replaces or updates an earlier value, what it replaced; otherwise empty>"}}]}}
At most 20 facts, most important first.

SESSION NOTE:
<<<
{note}
>>>"""

CANON = """Below are entity names (type: {typ}) extracted from many notes of one person's work history. Some names refer to \
the same real thing written differently (abbreviations, with/without repo name, singular/plural, extra words). Group ONLY \
names that clearly denote the same thing. Do not group merely related things (a project and one of its PRs are different).

Reply with JSON only: {{"groups": [["<best canonical name>", "<alias>", "<alias>", ...], ...]}} listing only groups with 2+ names.

NAMES:
{names}"""

SYNTH = """You write concept pages for a knowledge wiki of USER's work history. For EACH entity below you get its dated facts \
(oldest first; later facts can update or replace earlier ones). Write:
- "description": one sentence saying what the entity is.
- "current": 1-5 short bullets with what is true NOW (the latest values win; keep exact identifiers, numbers, IDs, SHAs).
- "changes": bullets "old -> new (YYYY-MM-DD)" for values that changed over time; empty list if none.
Never invent facts. Reply with JSON only: {{"entities": [{{"key": "<key as given>", "description": "...", "current": [...], "changes": [...]}}]}}

{blocks}"""


# published copy: the run had the user's label in place of USER (BAKEOFF_USER_LABEL)
EXTRACT, CANON, SYNTH = (x.replace("USER", common.USER_LABEL) for x in (EXTRACT, CANON, SYNTH))


def llm_json(tag: str, prompt: str, max_tokens: int = 4000) -> tuple[dict, dict]:
    c = common.llm_client(tag)
    last = None
    for attempt in range(4):
        try:
            r = c.chat.completions.create(model=common.MODEL, max_tokens=max_tokens, response_format={"type": "json_object"},
                                          messages=[{"role": "user", "content": prompt}])
            txt = r.choices[0].message.content or ""
            m = re.search(r"\{.*\}", txt, re.S)
            u = r.usage
            return json.loads(m.group(0)), {"inp": u.prompt_tokens, "out": u.completion_tokens}
        except Exception as ex:  # noqa: BLE001 - retried, then raised
            last = ex
            print(tag, "retry", attempt, str(ex)[:150], flush=True)
            time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"{tag}: {last}")


def sessions():
    """(n, path_in_bundle, meta, body) for each note, oldest first; n = corpus episode number from the file suffix."""
    out = []
    for p in sorted(A.rglob("*.md")):
        meta, body = parse_vault_note(p.read_text())
        n = int(p.stem.rsplit("_", 1)[1])
        rel = "/sessions/" + p.parent.relative_to(A / "Sessions").as_posix() + "/" + p.name
        out.append((n, rel, meta, body))
    return sorted(out, key=lambda x: (x[2]["date"], x[2].get("time", ""), x[0]))


def log_build(stage, rec):
    with _lock, open(W / "build_calls.jsonl", "a") as f:
        f.write(json.dumps(dict(stage=stage, ts=time.time(), **rec)) + "\n")


def extract():
    d = W / "extract"
    d.mkdir(parents=True, exist_ok=True)
    todo = [s for s in sessions() if not (d / f"{s[0]:04d}.json").exists()]
    print(len(todo), "to extract", flush=True)

    def run(s):
        n, rel, meta, body = s
        t = time.time()
        j, u = llm_json("distill-extract", EXTRACT.format(date=meta["date"], note=body))
        facts = [f for f in j.get("facts", []) if isinstance(f, dict) and f.get("entity") and f.get("fact")][:20]
        (d / f"{n:04d}.json").write_text(json.dumps({"n": n, "rel": rel, "date": meta["date"], "time": meta.get("time", ""),
                                                      "title": meta.get("title", ""), "summary": j.get("summary", ""),
                                                      "facts": facts}, ensure_ascii=False, indent=1))
        log_build("extract", {"n": n, "secs": round(time.time() - t, 1), **u})
        print("extract", n, len(facts), flush=True)

    with ThreadPoolExecutor(3) as ex:
        list(ex.map(run, todo))


def load_extracts():
    return [json.loads(p.read_text()) for p in sorted((W / "extract").glob("*.json"))]


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9#]+", " ", s.lower()).strip()


def canon():
    ex = load_extracts()
    names = defaultdict(Counter)  # type -> Counter(name)
    for e in ex:
        for f in e["facts"]:
            t = f.get("type") if f.get("type") in TYPES else "system"
            names[t][f["entity"].strip()] += 1
    mapping = {}
    for t, cnt in names.items():
        # deterministic first: same normalised string -> most frequent spelling
        bynorm = defaultdict(list)
        for nm, c in cnt.items():
            bynorm[norm(nm)].append((c, nm))
        reps = {}
        for k, lst in bynorm.items():
            best = max(lst)[1]
            for _, nm in lst:
                reps[nm] = best
        uniq = sorted(set(reps.values()), key=str.lower)
        groups = []
        for i in range(0, len(uniq), 350):
            chunk = uniq[i:i + 350]
            t0 = time.time()
            j, u = llm_json("distill-canon", CANON.format(typ=t, names="\n".join(chunk)), max_tokens=6000)
            log_build("canon", {"type": t, "names": len(chunk), "secs": round(time.time() - t0, 1), **u})
            groups += [g for g in j.get("groups", []) if isinstance(g, list) and len(g) >= 2]
        alias = {}
        for g in groups:
            g = [x for x in g if isinstance(x, str)]
            if len(g) >= 2:
                for x in g[1:]:
                    alias[x] = g[0]
        for nm, r in reps.items():
            mapping[f"{t}|{nm}"] = alias.get(r, r)
        print(t, len(cnt), "names ->", len(set(mapping[f'{t}|{n}'] for n in cnt)), "entities", flush=True)
    (W / "canon.json").write_text(json.dumps(mapping, ensure_ascii=False, indent=0))


def entities():
    """canonical (type, name) -> list of facts with date/source, oldest first."""
    mapping = json.loads((W / "canon.json").read_text())
    ent = defaultdict(list)
    for e in load_extracts():
        for f in e["facts"]:
            t = f.get("type") if f.get("type") in TYPES else "system"
            name = mapping.get(f"{t}|{f['entity'].strip()}", f["entity"].strip())
            ent[(t, name)].append({"date": e["date"], "time": e["time"], "n": e["n"], "rel": e["rel"], "title": e["title"],
                                   "fact": f["fact"].strip(), "change": (f.get("change") or "").strip()})
    for v in ent.values():
        v.sort(key=lambda x: (x["date"], x["time"], x["n"]))
    return ent


def ekey(t, name):
    return t + ":" + hashlib.sha1(name.encode()).hexdigest()[:10]


def synth():
    d = W / "synth"
    d.mkdir(parents=True, exist_ok=True)
    ent = entities()
    multi = [(k, v) for k, v in ent.items() if len(v) >= 2]
    multi.sort(key=lambda kv: -len(kv[1]))
    done = set()
    for p in d.glob("*.json"):
        for e in json.loads(p.read_text()).get("entities", []):
            done.add(e.get("key"))
    todo = [(k, v) for k, v in multi if ekey(*k) not in done]
    # batch: big entities (>=6 facts) alone; small ones 4 per call
    batches, small = [], []
    for k, v in todo:
        if len(v) >= 6:
            batches.append([(k, v)])
        else:
            small.append((k, v))
            if len(small) == 4:
                batches.append(small)
                small = []
    if small:
        batches.append(small)
    print(len(multi), "entities with >=2 facts;", len(todo), "to synthesise in", len(batches), "calls", flush=True)

    def run(i_b):
        i, b = i_b
        blocks = []
        for (t, name), facts in b:
            lines = [f"### key: {ekey(t, name)} | {TYPES[t][1]}: {name}"]
            for f in facts[-40:]:
                lines.append(f"- {f['date']}: {f['fact']}" + (f" (replaces: {f['change']})" if f["change"] else ""))
            blocks.append("\n".join(lines))
        t0 = time.time()
        j, u = llm_json("distill-synth", SYNTH.format(blocks="\n\n".join(blocks)), max_tokens=6000)
        name = hashlib.sha1("".join(ekey(*k) for k, _ in b).encode()).hexdigest()[:12]
        (d / f"{name}.json").write_text(json.dumps(j, ensure_ascii=False, indent=1))
        log_build("synth", {"entities": len(b), "secs": round(time.time() - t0, 1), **u})
        print("synth", i, len(b), flush=True)

    with ThreadPoolExecutor(3) as ex:
        list(ex.map(run, enumerate(batches)))


def slug(s: str, n: int = 70) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:n] or "concept"


def write():
    ent = entities()
    syn = {}
    for p in (W / "synth").glob("*.json"):
        for e in json.loads(p.read_text()).get("entities", []):
            if isinstance(e, dict) and e.get("key"):
                syn[e["key"]] = e
    root = DATA / "C" / "bundle"
    if root.exists():
        shutil.rmtree(root)
    # paths
    path = {}
    used = set()
    for (t, name) in ent:
        base = f"{TYPES[t][0]}/{slug(name)}"
        p, i = base, 2
        while p.lower() in used:
            p, i = f"{base}-{i}", i + 1
        used.add(p.lower())
        path[(t, name)] = p + ".md"
    # co-occurrence for Related links
    by_sess = defaultdict(set)
    for k, facts in ent.items():
        for f in facts:
            by_sess[f["n"]].add(k)
    titles = {}
    for (t, name), facts in ent.items():
        k = ekey(t, name)
        s = syn.get(k, {})
        desc = " ".join(str(s.get("description") or facts[-1]["fact"]).split())
        desc = desc[:197] + "..." if len(desc) > 200 else desc
        current = [str(x) for x in (s.get("current") or [facts[-1]["fact"]])]
        changes = [str(x) for x in (s.get("changes") or [])] + [
            f"{f['date']}: {f['fact']} (replaces: {f['change']})" for f in facts if f["change"] and not s]
        last = facts[-1]
        srcs, seen = [], set()
        for f in reversed(facts):
            if f["rel"] not in seen:
                seen.add(f["rel"])
                srcs.append(f)
        srcs = srcs[:20]
        sid = {f["rel"]: f"s{f['n']}" for f in srcs}
        rel_cnt = Counter()
        for f in facts:
            for o in by_sess[f["n"]]:
                if o != (t, name):
                    rel_cnt[o] += 1
        here = Path(path[(t, name)]).parent
        tags = [t] + area_tags(name + " " + " ".join(f["fact"] for f in facts[-10:]))
        fm = ["---", f"type: {TYPES[t][1]}", f"title: {yq(name)}", f"description: {yq(desc)}", f"tags: [{', '.join(tags)}]",
              "status: stable",
              f"generated: {{ by: \"r6b-distiller/claude-haiku-4-5\", at: \"{last['date']}T{last['time'] or '00:00'}:00-05:00\" }}",
              "sources:"]
        for f in srcs:
            fm += [f"  - id: {sid[f['rel']]}", f"    resource: {f['rel']}", f"    title: {yq(f['title'])}",
                   f"    last_modified: \"{f['date']}\""]
        fm += ["---", ""]
        body = [f"# {name}", "", desc, "", "## Current state", ""] + [f"- {c}" for c in current]
        if changes:
            body += ["", "## Changes", ""] + [f"- {c}" for c in changes]
        body += ["", "## Timeline", ""]
        for f in facts:
            ref = f"[^{sid[f['rel']]}]" if f["rel"] in sid else f" ([session]({f['rel']}))"
            body.append(f"- {f['date']}: {f['fact']}" + (f" (replaces: {f['change']})" if f["change"] else "") + ref)
        rel = [o for o, _ in rel_cnt.most_common(6)]
        if rel:
            body += ["", "## Related", ""]
            for o in rel:
                body.append(f"- [{o[1]}]({Path(path[o]).relative_to(here) if Path(path[o]).parent == here else '../' + path[o]})")
        body += [""] + [f"[^{sid[f['rel']]}]: [{f['title']}]({f['rel']})" for f in srcs]
        out = root / path[(t, name)]
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text("\n".join(fm) + "\n".join(body) + "\n")
        titles[(t, name)] = (desc, len(facts), last["date"])
    # indexes
    for t, (dirn, label) in TYPES.items():
        ks = sorted([k for k in ent if k[0] == t], key=lambda k: k[1].lower())
        lines = [f"# {label} concepts", ""] + [f"* [{k[1]}]({Path(path[k]).name}) - {titles[k][0]}" for k in ks]
        (root / dirn).mkdir(parents=True, exist_ok=True)
        (root / dirn / "index.md").write_text("\n".join(lines) + "\n")
    counts = Counter(k[0] for k in ent)
    root_idx = ["---", 'okf_version: "0.3"', "title: Hermes work history (distilled concepts)",
                "description: Projects, decisions, people, PRs, rules and systems distilled from " + common.USER_LABEL + "'s Hermes sessions, Nov 2 - Dec 7 2026, each with dated facts linking back to source sessions.",
                "---", "", "# Concepts", ""]
    root_idx += [f"* [{TYPES[t][1]}s]({TYPES[t][0]}/) - {counts[t]} concepts" for t in TYPES]
    root_idx += ["", "# History", "", "* [Change log](log.md) - dated creations and updates of concepts, newest first", ""]
    (root / "index.md").write_text("\n".join(root_idx))
    # log.md: one entry per fact; Creation for an entity's first fact, Update after, Change when it replaced a value
    byday = defaultdict(list)
    for k, facts in ent.items():
        for i, f in enumerate(facts):
            kind = "Change" if f["change"] else ("Creation" if i == 0 else "Update")
            byday[f["date"]].append(f"* **{kind}**: [{k[1]}]({path[k]}): {f['fact']}" +
                                    (f" (replaces: {f['change']})" if f["change"] else ""))
    log = ["# Concept Update Log", ""]
    for day in sorted(byday, reverse=True):
        log += [f"## {day}"] + byday[day] + [""]
    (root / "log.md").write_text("\n".join(log))
    print("C concepts", len(ent), dict(counts), "synthesised", sum(1 for k in ent if ekey(*k) in syn))

    # D = C concepts + B's raw OKF sessions, one bundle; root index + merged log
    droot = DATA / "D" / "bundle"
    if droot.exists():
        shutil.rmtree(droot)
    shutil.copytree(root, droot)
    shutil.copytree(BB / "sessions", droot / "sessions")
    idx = (root / "index.md").read_text().replace("(distilled concepts)", "(distilled concepts + raw sessions)")
    idx = idx.replace("# History", "# Sessions\n\n* [Sessions by month](sessions/) - the raw session notes the concepts cite, one concept per session\n\n# History")
    (droot / "index.md").write_text(idx)
    blog = (BB / "log.md").read_text().split("\n## ")[1:]
    bday = {b.split("\n", 1)[0]: [x for x in b.split("\n", 1)[1].splitlines() if x.strip()] for b in blog}
    log = ["# Update Log", ""]
    for day in sorted(set(byday) | set(bday), reverse=True):
        log += [f"## {day}"] + byday.get(day, []) + bday.get(day, []) + [""]
    (droot / "log.md").write_text("\n".join(log))
    for arm, r in (("C", root), ("D", droot)):
        print(arm, "index", build_index(r, DATA / arm / "index.sqlite", full_text=True))
    # C+log variant: same C bundle, but log.md is indexed as a document (non-conformant consumer; tests 'does log.md help')
    clog = DATA / "Clog" / "bundle"
    if clog.exists():
        shutil.rmtree(clog)
    shutil.copytree(root, clog)
    import vault_memory.index as vi
    from okfcommon import STOP, _orig, _parse_full
    db = DATA / "Clog" / "index.sqlite"
    for ext in ("", "-wal", "-shm"):
        Path(str(db) + ext).unlink(missing_ok=True)
    vi.parse_note = _parse_full
    try:
        print("Clog index", vi.VaultIndex(clog, db, exclude_globs=("index.md", "*/index.md"), stop=STOP).update())
    finally:
        vi.parse_note = _orig


if __name__ == "__main__":
    {"extract": extract, "canon": canon, "synth": synth, "write": write}[sys.argv[1]]()
