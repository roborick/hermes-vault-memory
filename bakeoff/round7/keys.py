"""Round 7 key matching for failure-stage attribution (deterministic, no LLM).

A key group (list of lowercase words/phrases) matches a text when every element occurs within WINDOW characters of
an occurrence of the group's first element. Used on (a) a full text dump of a system's store (stage 1: retained?)
and (b) the context the reader saw (stage 2/3: retrieved? superseded record present?).
"""
import re

WINDOW = 400


def norm(t: str) -> str:
    t = t.lower().replace("\\n", " ").replace("\u2019", "'").replace("**", "")
    return re.sub(r"\s+", " ", t)


def group_match(text: str, group) -> bool:
    first, rest = group[0], group[1:]
    start = 0
    while True:
        i = text.find(first, start)
        if i < 0:
            return False
        win = text[max(0, i - WINDOW): i + len(first) + WINDOW]
        if all(w in win for w in rest):
            return True
        start = i + 1


def any_match(text: str, groups) -> bool:
    if not groups:
        return False
    t = norm(text)
    return any(group_match(t, g) for g in groups)
