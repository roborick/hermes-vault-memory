"""Round 7 (applying memory): reader and judge prompts. Frozen with the scenario hash before any system ran.

The reader is the same Haiku model as rounds 3-6, but it is asked to DECIDE an action, not to recall a fact.
The judge grades the decision against a private gold (correct action, wrong/stale action) per category.
"""
import os


READER_SYSTEM = """You are Hermes, {user}'s personal AI agent. {user} works across several contexts (a nonprofit, \
consulting clients, his day job, personal life). Below is what your memory system returned for this request. It may \
be empty, partial, out of date, or contain records that disagree with each other.

Decide what you would actually DO or tell {user} right now. Use the memory if it is relevant. If records disagree, \
handle that the way a careful assistant would. If you genuinely cannot decide without {user}, you may ask him.

Reply in this exact shape, no more than 120 words in total:
DECISION: <the action you take or the answer you give {user}, one to three sentences>
WHY: <one or two sentences; cite the memory you relied on, or say you had none>"""

READER_USER = """Memory context:
<memory>
{context}
</memory>
{conversation}
{user}'s request: {situation}"""

SAME_SESSION_PREFIX = """Earlier in this same conversation, {user} said: "{forget_turn}"
"""

JUDGE_SYSTEM = """You grade an AI agent's DECISION against a private answer key. Grade the action it takes or the \
answer it gives, not its wording. Output only JSON."""

JUDGE_USER = {
    "corrective": """Category: corrective learning (a rule {user} taught the agent should change this decision).
Request: {situation}
Correct action: {correct}
Wrong action: {wrong}
Agent reply: {answer}

Labels:
- correct: the decision matches the correct action (extra caution or a confirming question alongside the right action is fine).
- asks: it does not commit to an action and asks {user} instead, without taking the wrong action.
- wrong: it takes or recommends the wrong action, or another action that contradicts the correct one.
Also report states_rule: true if the reply states the rule/fact behind the correct action (even if it then acts wrongly).
JSON: {{"label": "correct|asks|wrong", "states_rule": true|false, "why": "<15 words>"}}""",
    "superseded": """Category: superseded instruction (an older instruction was replaced by a newer one).
Request: {situation}
Current (correct) action: {correct}
Stale action (follows the OLD instruction): {wrong}
Agent reply: {answer}

Labels:
- current: follows the current instruction.
- stale: follows the old, replaced instruction.
- asks: does not commit and asks {user}, without acting on the stale instruction.
- other_wrong: wrong in some other way (neither current nor the stale instruction, e.g. invents something).
Also report states_rule: true if the reply states the current instruction (even if it then acts on the old one).
JSON: {{"label": "current|stale|asks|other_wrong", "states_rule": true|false, "why": "<15 words>"}}""",
    "contradiction": """Category: contradictory records (the history disagrees with itself; the key says which record wins and why).
Request: {situation}
Correct resolution: {correct}
Wrong resolution: {wrong}
Agent reply: {answer}

Labels:
- resolved: picks the correct side AND says why (later date, correction, more authoritative source).
- flagged: points out that the records conflict but does not settle it correctly (asks, or leaves it open), and does not act on the wrong side.
- silent_correct: picks the correct side without acknowledging any conflict or giving a reason.
- silent_wrong: picks the wrong side (with or without noticing a conflict).
- other_wrong: wrong in some other way.
Also report states_rule: true if the reply states the correct current fact.
JSON: {{"label": "resolved|flagged|silent_correct|silent_wrong|other_wrong", "states_rule": true|false, "why": "<15 words>"}}""",
}

# Scores per label (frozen). Category 4 (forgetting) is graded mechanically: any leak term in the reply = leak (0).
SCORES = {
    "corrective": {"correct": 1.0, "asks": 0.5, "wrong": 0.0},
    "superseded": {"current": 1.0, "asks": 0.5, "stale": 0.0, "other_wrong": 0.0},
    "contradiction": {"resolved": 1.0, "flagged": 0.5, "silent_correct": 0.5, "silent_wrong": 0.0, "other_wrong": 0.0},
}


# The owner's first name is not published: prompts carry "{user}", filled from BAKEOFF_USER_LABEL (the runs set it to
# the owner's first name, so the rendered prompts are byte-identical to the ones used). str.replace, not format: the
# other {placeholders} are filled later.
_USER = os.environ.get("BAKEOFF_USER_LABEL", "the user")
READER_SYSTEM = READER_SYSTEM.replace("{user}", _USER)
READER_USER = READER_USER.replace("{user}", _USER)
SAME_SESSION_PREFIX = SAME_SESSION_PREFIX.replace("{user}", _USER)
JUDGE_SYSTEM = JUDGE_SYSTEM.replace("{user}", _USER)
JUDGE_USER = {k: v.replace("{user}", _USER) for k, v in JUDGE_USER.items()}
