"""Round 9: build the Brutha default Character and playbooks from the bake-off store, the way Brutha's docs intend.

  BRUTHA_ARM=brutha-char python -I -m bakeoff.round9.build_character <brutha-mcp wrapper> <out.json>

Brutha's built-in Steward Character (rule 2) sets a Character up by asking the user three questions (role and
workspace; standing rules and preferences; key decisions and goals), then calling character_save(...,
is_default_primer=true). Rule 3 keeps the core persona <= 3,500 chars and moves situational rules into playbooks
(character_playbook_save), loaded on demand through character_playbook_get.

Here nobody answers in person: the corpus does. Each Steward question becomes one memory_synthesize call (Brutha's
own "gather what I know about X" tool; it runs no LLM and asks the agent to compose the brief). The agent model (the
round's Claude Haiku 5.5 reader, via the subscription proxy) composes the persona and playbooks from those three
dossiers under the Steward's own rules, quoted verbatim from character_activate("brutha"). Brutha's tools save them.
The composer never sees any question, gold answer or probe.
"""
import json
import re
import sys
import time

from bakeoff import common
from bakeoff.adapters.agentsview import MCP

SUBJECTS = {  # one per Steward question (rule 2)
    "role": "the user's role, projects, organizations, accounts and how he works with his assistant",
    "rules": "standing rules, preferences and guardrails the user wants followed in every session",
    "decisions": "key decisions, active goals and current defaults the user has set",
}
MAX_PERSONA = 3500
KINDS = {"rule": "rule", "rules": "rule", "workflow": "workflow", "checklist": "checklist", "reference": "reference"}  # DB CHECK values

COMPOSER = """You are setting up a Brutha Character for a user, following Brutha's built-in Steward instructions, quoted
below. The user is not here to answer the Steward's setup questions, so his answers come from his own memory store:
for each question you get the memories Brutha's memory_synthesize tool returned, with its synthesis_instruction.

Steward instructions (verbatim):
<steward>
{steward}
</steward>

Write:
1. persona: the Core Persona for the user's assistant (an orchestration assistant in a chat and kanban harness),
   at most {maxp} characters. Stable identity and role, tone, and the universal standing rules and preferences that
   apply to every session.
2. playbooks: situational rules, workflows and checklists keyed to specific tasks (for example release or merge
   procedure, disk cleanup, alerts), each with a short when_to_use trigger. As many as the material supports, each at
   most 2,500 characters.
Use ONLY what the memories below support. When memories disagree, keep the newer one. Do not invent rules.
Reply with JSON only: {{"slug": "...", "display_name": "...", "persona": "...",
"playbooks": [{{"playbook_slug": "...", "title": "...", "kind": "rule|workflow|checklist|reference",
"when_to_use": "...", "content": "..."}}]}}

{dossiers}"""


def main():
    srv, out = sys.argv[1], sys.argv[2]
    log = {"started": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "steps": []}
    m = MCP([srv])
    try:
        steward = json.loads(m.call("character_activate", {"slug": "brutha", "read_only": True})[0])["character"]["content"]
        steward = steward[steward.find("### 2."):steward.find("### 4.")]
        dossiers = []
        for key, subj in SUBJECTS.items():
            t = time.time()
            text, raw = m.call("memory_synthesize", {"subject": subj})
            d = json.loads(text)
            log["steps"].append({"tool": "memory_synthesize", "subject": subj, "secs": round(time.time() - t, 2),
                                 "count": len(d.get("memories", [])), "chars": len(text)})
            mem = [{"id": x["id"][:8], "date": x.get("created_at"), "source_kind": x.get("source_kind"),
                    "content": x["content"][:3000]} for x in d.get("memories", [])]
            dossiers.append(f"## Steward question: {key} (memory_synthesize subject: {subj!r})\n"
                            f"synthesis_instruction: {d.get('synthesis_instruction')}\n"
                            + json.dumps(mem, ensure_ascii=False, indent=0))
        prompt = COMPOSER.format(steward=steward, maxp=MAX_PERSONA, dossiers="\n\n".join(dossiers))
        log["composer_prompt_chars"] = len(prompt)
        spec = None
        for attempt in range(3):
            r = common.llm_client("r9-character").chat.completions.create(
                model=common.MODEL, messages=[{"role": "user", "content": prompt}])
            txt = r.choices[0].message.content or ""
            try:
                spec = json.loads(re.search(r"\{.*\}", txt, re.S).group(0))
                if len(spec["persona"]) <= MAX_PERSONA:
                    break
                prompt += f"\n\nYour last persona was {len(spec['persona'])} characters; the limit is {MAX_PERSONA}."
            except Exception as e:  # noqa: BLE001
                log["steps"].append({"composer_parse_error": str(e), "attempt": attempt})
        log["spec"] = spec
        if not spec or len(spec["persona"]) > MAX_PERSONA:
            raise SystemExit("composer did not return a valid persona; see log")
        t = time.time()
        text, raw = m.call("character_save", {"slug": spec["slug"], "display_name": spec["display_name"],
                                              "content": spec["persona"], "workspace": "personal",
                                              "is_default_primer": True})
        log["steps"].append({"tool": "character_save", "secs": round(time.time() - t, 3), "reply": json.loads(text)})
        for pb in spec.get("playbooks", []):
            args = {"slug": spec["slug"], "playbook_slug": pb["playbook_slug"], "title": pb["title"],
                    "kind": KINDS.get(pb.get("kind"), "rule"), "when_to_use": pb["when_to_use"], "content": pb["content"],
                    "workspace": "personal"}
            text, raw = m.call("brutha_tool_call", {"tool": "character_playbook_save", "arguments": args})
            log["steps"].append({"tool": "brutha_tool_call/character_playbook_save", "playbook": pb["playbook_slug"],
                                 "is_error": bool(raw.get("isError")), "reply": text[:400]})
        text, raw = m.call("primer", {})
        log["primer_after"] = text
    finally:
        m.close()
        json.dump(log, open(out, "w"), indent=1, ensure_ascii=False)
    print(json.dumps([s if "reply" not in s else {k: v for k, v in s.items() if k != "reply"} for s in log["steps"]],
                     indent=0))
    print("persona chars", len(spec["persona"]), "playbooks", len(spec.get("playbooks", [])),
          "primer chars", len(log["primer_after"]))


if __name__ == "__main__":
    main()
