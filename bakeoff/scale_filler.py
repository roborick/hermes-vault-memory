"""Synthetic filler for the round-4 scale test. Templated, seeded, no LLM, no real people or client data.

Every organisation, person, host and project name is generated from syllables, every ID is random. The word lists
(tech names, verbs, components, failure reasons, fixes, preferences, regions) come from a vocabulary JSON. For round 4 we used
a private vocabulary chosen to overlap the real corpus's keywords, so the filler competes for the same search terms
instead of being trivially separable noise. That file stays private because the word choice itself describes the
private corpus. `scale_vocab.example.json` is a generic stand-in with the same shape; for your own test, put words
from your own notes in it.

    python -m bakeoff.scale_filler <out.jsonl> --vocab <vocab.json> [--memories 100000] [--sessions 11000] [--seed 4]

Round 4 ran: --memories 100000 --sessions 11000 --seed 4 (111,000 rows; x10 = the first 18,930 rows).
Each line: {"id", "kind": "memory"|"session", "date": "YYYY-MM-DD", "time": "HH:MM", "title", "turns": [[role, text], ...]}
A memory is one short turn (Hermes-memory sized, ~200-600 chars); a session is a 4-14 turn chat (~3-12 KB).
"""
from __future__ import annotations

import argparse
import json
import random
from datetime import date, timedelta

SYL = ["ka", "lo", "ver", "tan", "mi", "sor", "bel", "dra", "quin", "ost", "par", "ri", "zen", "hol", "mar", "vex",
       "tul", "nor", "cas", "fen", "lis", "gor", "pim", "ru", "sal", "tor", "ul", "wen", "yor", "bri"]
TECH: list[str] = []
VERBS: list[str] = []
THINGS: list[str] = []
REASONS: list[str] = []
FIXES: list[str] = []
PREFS: list[str] = []
REGIONS: list[str] = []


def load_vocab(path: str) -> None:
    v = json.load(open(path))
    for k in ("TECH", "VERBS", "THINGS", "REASONS", "FIXES", "PREFS", "REGIONS"):
        globals()[k][:] = v[k]


def name(r: random.Random, parts=2) -> str:
    return "".join(r.choice(SYL) for _ in range(parts)).capitalize()


def person(r):
    return f"{name(r)} {name(r, 3)}"


def org(r):
    return f"{name(r, 3)} {r.choice(['Labs', 'Works', 'Health', 'Logistics', 'Studio', 'Foundation', 'Systems', 'Co'])}"


def host(r):
    return f"{name(r).lower()}-{r.choice(['prod', 'stg', 'dev', 'edge', 'db', 'worker'])}-{r.randint(1, 40)}"


def ident(r):
    return r.choice([f"PR #{r.randint(10, 2400)}", f"card t_{r.getrandbits(32):08x}", f"incident {r.randint(1000, 99999)}",
                     f"workflow {r.randint(1000000, 9999999)}", f"commit {r.getrandbits(40):010x}",
                     f"service P{''.join(r.choice('ABCDEFGHJKLMNPQRSTUVWXYZ0123456789') for _ in range(6))}"])


def memory_text(r: random.Random) -> str:
    t = r.randrange(8)
    p, o, h, tech = person(r), org(r), host(r), r.choice(TECH)
    if t == 0:
        s = f"{p} at {o} {r.choice(PREFS)}. Confirmed on {ident(r)}."
    elif t == 1:
        s = (f"{o}: {r.choice(VERBS)} {r.choice(THINGS)} on {h} ({tech}) because {r.choice(REASONS)}; "
             f"fix was that we {r.choice(FIXES)}. Tracked in {ident(r)}.")
    elif t == 2:
        s = (f"{o} alerts from {tech} route to {ident(r)}; on-call is {p}. Auto-resolve after {r.choice([300, 600, 900, 1800])}s, "
             f"so a repeat inside that window may not page again.")
    elif t == 3:
        s = (f"Decision for {o}: use {tech} for {r.choice(THINGS)} instead of {r.choice(TECH)}. "
             f"Reason: {r.choice(REASONS)}. Owner {p}. Revisit after {ident(r)}.")
    elif t == 4:
        s = (f"{p} changed the {o} default from {r.randint(2, 64)} to {r.randint(2, 64)} workers on {h}; "
             f"old value caused {r.choice(REASONS)}.")
    elif t == 5:
        s = (f"Lesson ({o}): before you {r.choice(VERBS)} {r.choice(THINGS)}, check {tech} first, because "
             f"{r.choice(REASONS)}. {p} hit this on {ident(r)}.")
    elif t == 6:
        s = (f"{o} account facts: plan {r.choice(['Free', 'Team', 'Pro', 'Business'])}, {r.randint(1, 40)} seats, "
             f"region {r.choice(REGIONS)}, billing contact {p}, id {r.randint(10**6, 10**9)}.")
    else:
        s = (f"{p} asked to {r.choice(VERBS)} {r.choice(THINGS)} for {o} by {r.choice(['Friday', 'month end', 'the release', 'tomorrow'])}; "
             f"blocked on {ident(r)} until {r.choice(REASONS)} is fixed.")
    extra = r.randint(0, 4)
    for _ in range(extra):
        s += f" Also: {r.choice(VERBS)} {r.choice(THINGS)} ({r.choice(TECH)}) — {r.choice(FIXES)}."
    return s


def session_turns(r: random.Random) -> list[list[str]]:
    o, h, tech = org(r), host(r), r.choice(TECH)
    thing = r.choice(THINGS)
    turns = [["user", f"Can you {r.choice(VERBS)} {thing} for {o}? It's on {h} and uses {tech}. {r.choice(REASONS).capitalize()}."]]
    for _ in range(r.randint(2, 7)):
        steps = "\n".join(f"{i}. {r.choice(VERBS).capitalize()} {r.choice(THINGS)} ({r.choice(TECH)}): {r.choice(FIXES)}."
                          for i in range(1, r.randint(3, 8)))
        turns.append(["assistant", f"I checked {h}. {memory_text(r)}\n\nPlan:\n{steps}\n\nRisk: {r.choice(REASONS)}. "
                                   f"I'll track it on {ident(r)}."])
        turns.append(["user", r.choice(["Go ahead, but keep it reversible.",
                                        f"What about {r.choice(TECH)}? {person(r)} mentioned {r.choice(REASONS)}.",
                                        f"Ok. Also {r.choice(VERBS)} {r.choice(THINGS)} while you're there.",
                                        "Hold off until tomorrow.", f"Do it. Post the result on {ident(r)}."])])
    turns.append(["assistant", f"Done: {r.choice(FIXES)}. Verified on {h}. {memory_text(r)}"])
    return turns


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--vocab", required=True)
    ap.add_argument("--memories", type=int, default=100_000)
    ap.add_argument("--sessions", type=int, default=10_000)
    ap.add_argument("--seed", type=int, default=4)
    a = ap.parse_args()
    load_vocab(a.vocab)
    r = random.Random(a.seed)
    d0 = date(2025, 6, 1)
    span = (date(2026, 12, 6) - d0).days
    rows = []
    for i in range(a.memories):
        txt = memory_text(r)
        rows.append({"id": f"fill_mem_{i:06d}", "kind": "memory", "title": txt[:60], "turns": [["assistant", txt]]})
    for i in range(a.sessions):
        t = session_turns(r)
        rows.append({"id": f"fill_ses_{i:05d}", "kind": "session", "title": t[0][1][:60], "turns": t})
    r.shuffle(rows)  # any prefix is a proportional mix, so 10x is just the first slice
    with open(a.out, "w") as f:
        for row in rows:
            d = d0 + timedelta(days=r.randrange(span))
            row["date"], row["time"] = d.isoformat(), f"{r.randrange(24):02d}:{r.randrange(60):02d}"
            f.write(json.dumps(row) + "\n")


if __name__ == "__main__":
    main()
